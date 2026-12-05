"""Static deployment consistency checks. Does not replace kubectl or runtime tests."""
from pathlib import Path
import xml.etree.ElementTree as ET
import yaml

root = Path(__file__).resolve().parents[1]
stack = yaml.safe_load((root / 'compose.yaml').read_text())
services = stack['services']
assert [name for name, value in services.items() if value.get('ports')] == ['api-gateway']
assert stack['networks']['backend']['internal'] is True
assert services['api-gateway']['ports'] == ['127.0.0.1:8080:8080']
assert 'payment-egress' in services['payment-service']['networks']
assert all('backend' in value['networks'] for value in services.values())
assert 'EXTERNAL' not in services['kafka']['environment']['KAFKA_ADVERTISED_LISTENERS']
assert len(services) == 11
for name in ['user-service', 'auth-service', 'api-gateway', 'order-service', 'payment-service']:
    assert services[name]['environment']['SPRING_PROFILES_ACTIVE'] == 'docker'
    assert '/actuator/health/readiness' in services[name]['healthcheck']['test'][-1]
    assert (root / services[name]['build']['context'] / 'Dockerfile').is_file(), name

objects = []
for path in sorted((root / 'k8s').glob('*.yaml')):
    if path.name != 'kustomization.yaml':
        objects.extend(yaml.safe_load_all(path.read_text()))
by_kind = {}
for obj in objects:
    by_kind.setdefault(obj['kind'], {})[obj['metadata']['name']] = obj
    if obj['kind'] != 'Namespace':
        assert obj['metadata']['namespace'] == 'java-advanced'
assert len(by_kind['Deployment']) == 11
assert len(by_kind['Service']) == 11
assert len(by_kind['PersistentVolumeClaim']) == 5
assert len(by_kind['ConfigMap']) == 11
for name, dep in by_kind['Deployment'].items():
    pod = dep['spec']['template']['spec']
    c = pod['containers'][0]
    for probe in ['startupProbe', 'livenessProbe', 'readinessProbe']:
        assert probe in c, (name, probe)
    assert dep['spec']['selector']['matchLabels'] == dep['spec']['template']['metadata']['labels']
    svc = by_kind['Service'][name]
    assert svc['spec']['type'] == 'ClusterIP'
    assert svc['spec']['selector'] == dep['spec']['selector']['matchLabels']
    assert svc['spec']['ports'][0]['targetPort'] == c['ports'][0]['containerPort']
    cfg = by_kind['ConfigMap'][name + '-config']['data']
    assert all(isinstance(v, str) for v in cfg.values())
    assert not any('${' in v for v in cfg.values()), name
    assert c['envFrom'][0]['configMapRef']['name'] == name + '-config'
    assert not any(k in cfg for k in ['POSTGRES_PASSWORD','DB_PASSWORD','AUTH_DB_PASSWORD','AUTH_REGISTRATION_KEY','PAYMENT_MONGODB_URI'])
    for volume in pod.get('volumes', []):
        if 'persistentVolumeClaim' in volume:
            assert volume['persistentVolumeClaim']['claimName'] in by_kind['PersistentVolumeClaim']
ingress = by_kind['Ingress']['java-advanced']
assert ingress['spec']['rules'][0]['http']['paths'][0]['backend']['service']['name'] == 'api-gateway'
for path in root.glob('*.yaml'):
    list(yaml.safe_load_all(path.read_text()))
for repo in root.parent.iterdir():
    if repo.is_dir() and (repo / 'pom.xml').exists():
        ET.parse(repo / 'pom.xml')
        assert (repo / 'mvnw').exists() and (repo / 'mvnw.cmd').exists()
print('PASS: Compose/K8s consistency, 11 workloads/services, 5 PVCs, probes, Secret references, POM XML and wrappers')
