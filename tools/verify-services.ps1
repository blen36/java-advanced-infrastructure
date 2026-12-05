param([string]$ProjectRoot = (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent))
$ErrorActionPreference = 'Stop'
& docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop before running integration tests' }
foreach ($repo in @('user-service','authentication-service','api-gateway','order-service','payment-service')) {
    Push-Location (Join-Path $ProjectRoot $repo)
    try {
        & .\mvnw.cmd -B -ntp clean verify
        if ($LASTEXITCODE -ne 0) { throw "Tests failed in $repo. Stop and inspect the first error." }
    } finally { Pop-Location }
}
Write-Host 'All five Maven verify commands passed.'
