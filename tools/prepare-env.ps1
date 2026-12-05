$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function New-Secret {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([BitConverter]::ToString($bytes)).Replace('-', '').ToLowerInvariant()
}
if (-not (Test-Path '.env')) {
    $userPassword = New-Secret
    $authPassword = New-Secret
    $orderPassword = New-Secret
    $mongoPassword = New-Secret
    $registrationKey = New-Secret
    $text = @"
USER_DB_PASSWORD=$userPassword
AUTH_DB_PASSWORD=$authPassword
AUTH_REGISTRATION_KEY=$registrationKey
ORDER_DB_NAME=order_service_db
ORDER_DB_USER=order_app
ORDER_DB_PASSWORD=$orderPassword
PAYMENT_MONGO_USER=payment_app
PAYMENT_MONGO_PASSWORD=$mongoPassword
PAYMENT_MONGO_DB=payment_service_db
PAYMENT_MONGODB_URI_DOCKER=mongodb://payment_app:${mongoPassword}@payment-mongodb:27017/payment_service_db?authSource=admin&serverSelectionTimeoutMS=5000
PAYMENT_EVENTS_TOPIC=payment-events
RANDOM_API_URL=https://www.random.org
"@
    [IO.File]::WriteAllText((Join-Path $PWD '.env'), $text, (New-Object Text.UTF8Encoding($false)))
    Write-Host '.env created for a NEW development database. Keep existing DB credentials when reusing volumes.'
} else { Write-Host 'Existing .env preserved.' }
& java tools/GenerateJwtKeys.java secrets
if ($LASTEXITCODE -ne 0) { throw 'Key preparation failed' }
