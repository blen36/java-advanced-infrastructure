$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path '.env')) { throw 'Run tools/prepare-env.ps1 or restore .env first' }
& kubectl --context=minikube apply -f k8s/00-namespace.yaml
if ($LASTEXITCODE -ne 0) { throw 'Cannot access Minikube' }
# Use a private temporary env file so secret values never appear in command arguments.
$wanted = @('USER_DB_PASSWORD','AUTH_DB_PASSWORD','AUTH_REGISTRATION_KEY','ORDER_DB_PASSWORD','PAYMENT_MONGO_PASSWORD','PAYMENT_MONGODB_URI_DOCKER')
$entries = @{}
Get-Content '.env' | ForEach-Object {
    if ($_ -match '^([A-Z_]+)=(.*)$' -and $wanted -contains $Matches[1]) { $entries[$Matches[1]] = $Matches[2] }
}
foreach ($key in $wanted) { if ([string]::IsNullOrWhiteSpace($entries[$key])) { throw "Missing $key in .env" } }
$temp = [IO.Path]::GetTempFileName()
try {
    $lines = $wanted | ForEach-Object { "$_=$($entries[$_])" }
    [IO.File]::WriteAllLines($temp, [string[]]$lines, (New-Object Text.UTF8Encoding($false)))
    $manifest = & kubectl --context=minikube -n java-advanced create secret generic application-secrets --from-env-file=$temp --dry-run=client -o yaml
    if ($LASTEXITCODE -ne 0) { throw 'Cannot prepare application Secret' }
    $manifest | & kubectl --context=minikube apply -f -
    if ($LASTEXITCODE -ne 0) { throw 'Cannot apply application Secret' }
    $manifest = & kubectl --context=minikube -n java-advanced create secret generic jwt-keys --from-file=auth-private-key.pem=secrets/private-key.pem --from-file=auth-public-key.pem=secrets/public-key.pem --dry-run=client -o yaml
    if ($LASTEXITCODE -ne 0) { throw 'Cannot prepare JWT Secret' }
    $manifest | & kubectl --context=minikube apply -f -
    if ($LASTEXITCODE -ne 0) { throw 'Cannot apply JWT Secret' }
} finally { Remove-Item $temp -Force }
