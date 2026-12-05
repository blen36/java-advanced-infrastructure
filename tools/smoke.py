"""End-to-end tests through Gateway. Creates uniquely named demo data; never deletes volumes."""
import argparse
import datetime as dt
import json
import secrets
import subprocess
import time
import urllib.error
import urllib.request


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--base-url', default='http://localhost:8080')
    p.add_argument('--host', help='Ingress Host header, e.g. java-advanced.local')
    p.add_argument('--mode', choices=['compose', 'k8s'], required=True,
                   help='Used only to promote this test run\'s new admin account in Auth DB')
    p.add_argument('--expected-payment-status', choices=['SUCCESS', 'FAILED'], help='Assert fixture response status')
    args = p.parse_args()
    base = args.base_url.rstrip('/')
    tag = secrets.token_hex(6)
    password = secrets.token_urlsafe(24)
    checks = 0

    def api(method, path, body=None, token=None, expected=200):
        nonlocal checks
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        if args.host:
            headers['Host'] = args.host
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers=headers, method=method)
        try:
            response = urllib.request.urlopen(req, timeout=40)
        except urllib.error.HTTPError as ex:
            response = ex
        with response:
            status, data = response.status, response.read()
        if status != expected:
            # Never include response bodies: login responses contain tokens.
            raise AssertionError(f'{method} {path}: expected {expected}, received {status}')
        checks += 1
        if not data or status >= 400:
                return None
        return json.loads(data)

    def register(login, email=None, expected=201):
        return api('POST', '/api/auth/register', {'name': 'Smoke', 'surname': 'Test',
                   'birthDate': '2000-01-01', 'email': email or login + '@example.test',
                   'login': login, 'password': password}, expected=expected)

    def login(name):
        return api('POST', '/api/auth/login', {'login': name, 'password': password})

    # Admin privileges are granted only to the fixture just created by this run.
    admin_name = 'smoke_admin_' + tag
    register(admin_name)
    sql = f"UPDATE credentials SET role='ADMIN' WHERE login='{admin_name}' AND role='USER';"
    if args.mode == 'compose':
        command = ['docker', 'compose', 'exec', '-T', 'auth-postgres', 'psql', '-U', 'auth_service',
                   '-d', 'authentication_service_db', '-v', 'ON_ERROR_STOP=1', '-c', sql]
    else:
        command = ['kubectl', '--context=minikube', '-n', 'java-advanced', 'exec', 'deploy/auth-postgres',
                   '--', 'psql', '-U', 'auth_service', '-d', 'authentication_service_db', '-v', 'ON_ERROR_STOP=1', '-c', sql]
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    admin = login(admin_name)['accessToken']
    user_name = 'smoke_user_' + tag
    user = register(user_name)
    uid = user['userId']
    pair = login(user_name)
    token = pair['accessToken']
    other = register('smoke_other_' + tag)
    api('GET', '/api/users/' + str(uid), token=token)
    api('PUT', f'/api/users/{uid}', {'name': 'Smoke', 'surname': 'Updated', 'birthDate': '2000-01-01',
        'email': user_name + '@example.test'}, token=token)
    api('PATCH', f'/api/users/{uid}/status', {'active': False}, token=admin)
    api('GET', f'/api/users/{uid}', token=token, expected=403)
    api('PATCH', f'/api/users/{uid}/status', {'active': True}, token=admin)
    api('GET', '/api/users/' + str(other['userId']), token=token, expected=403)
    api('GET', '/api/users', token=token, expected=403)
    api('GET', '/api/users', expected=401)
    api('GET', '/api/users', token=admin)
    api('POST', '/api/auth/credentials', {}, token=admin, expected=403)
    api('POST', '/internal/users', {}, token=admin, expected=404 if args.mode == 'k8s' else 403)
    api('GET', '/api/auth/validate', token=token)
    # Even a bogus/expired access header must not prevent refresh-body authentication.
    fresh = api('POST', '/api/auth/refresh', {'refreshToken': pair['refreshToken']}, token='expired.invalid.token')
    api('POST', '/api/auth/refresh', {'refreshToken': pair['refreshToken']}, expected=401)
    token = fresh['accessToken']
    api('GET', '/api/users/' + str(uid), token=fresh['refreshToken'], expected=401)
    print('PASS: registration, JWT, refresh rotation, access controls')

    # Confirm distributed registration compensation using the same profile email on retry.
    email = 'rollback_' + tag + '@example.test'
    register(user_name, email, expected=409)
    register('smoke_retry_' + tag, email)
    print('PASS: duplicate-login rollback releases the newly created profile')

    cards = []
    card_body = {'number': '4111111111111111', 'holder': 'SMOKE TEST', 'expirationDate': '2099-12-31'}
    for _ in range(5):
        cards.append(api('POST', f'/api/users/{uid}/cards', card_body, token, 201))
    api('GET', f'/api/users/{uid}', token=token)  # populate Redis cache
    card_id = cards[0]['id']
    api('PATCH', f'/api/cards/{card_id}/status', {'active': False}, token=token)
    api('POST', f'/api/users/{uid}/cards', card_body, token, 409)
    profile = api('GET', f'/api/users/{uid}', token=token)
    assert next(c for c in profile['paymentCards'] if c['id'] == card_id)['active'] is False
    api('DELETE', f'/api/cards/{card_id}', token=token, expected=204)
    api('POST', f'/api/users/{uid}/cards', card_body, token, 201)
    print('PASS: total five-card limit, CRUD and Redis invalidation')

    item = api('POST', '/api/items', {'name': 'Smoke item ' + tag, 'price': '19.99'}, admin, 201)
    api('POST', '/api/items', {'name': 'Forbidden', 'price': '1.00'}, token, 403)
    order = api('POST', '/api/orders', {'email': user_name + '@example.test',
                'items': [{'itemId': item['id'], 'quantity': 2}]}, token, 201)
    oid = order['id']
    assert str(order['totalPrice']) in ('39.98',)
    api('PUT', f'/api/orders/{oid}', {'items': [{'itemId': item['id'], 'quantity': 2}]}, token=token)
    api('GET', '/api/orders?userId=' + str(uid), token=token)
    disposable = api('POST', '/api/orders', {'email': user_name + '@example.test',
                    'items': [{'itemId': item['id'], 'quantity': 1}]}, token, 201)
    api('DELETE', '/api/orders/' + str(disposable['id']), token=token, expected=204)
    api('GET', '/api/orders/' + str(disposable['id']), token=token, expected=404)
    other_token = login('smoke_other_' + tag)['accessToken']
    api('GET', f'/api/orders/{oid}', token=other_token, expected=403)
    api('POST', '/api/payments', {'orderId': oid}, other_token, 403)
    payment = api('POST', '/api/payments', {'orderId': oid}, token, 201)
    if args.expected_payment_status:
        assert payment['status'] == args.expected_payment_status, 'Smoke fixture was not active'
    expected_order_status = {'SUCCESS': 'PAID', 'FAILED': 'PAYMENT_FAILED'}[payment['status']]
    deadline = time.monotonic() + 90
    while True:
        view = api('GET', f'/api/orders/{oid}', token=token)
        if view['status'] == expected_order_status:
            break
        if time.monotonic() > deadline:
            raise AssertionError('Kafka event did not update the order within 90 seconds')
        time.sleep(2)
    api('GET', '/api/payments/' + payment['id'], token=other_token, expected=403)
    if payment['status'] == 'SUCCESS':
        api('POST', '/api/payments', {'orderId': oid}, token, 409)
    now = dt.datetime.now(dt.timezone.utc)
    start = (now - dt.timedelta(days=1)).isoformat().replace('+00:00', 'Z')
    end = (now + dt.timedelta(days=1)).isoformat().replace('+00:00', 'Z')
    api('GET', '/api/payments?orderId=' + str(oid), token=token)
    api('GET', f'/api/payments/total?from={start}&to={end}', token=token)
    api('GET', f'/api/payments/total/all?from={start}&to={end}', token=token, expected=403)
    api('GET', f'/api/payments/total/all?from={start}&to={end}', token=admin)
    print('PASS: Order -> Payment -> MongoDB/outbox -> Kafka -> Order (' + expected_order_status + ')')
    print(f'PASS: {checks} HTTP checks. Demo data retained with suffix {tag}.')


if __name__ == '__main__':
    main()
