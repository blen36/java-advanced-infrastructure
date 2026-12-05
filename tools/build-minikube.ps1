$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$images = [ordered]@{
    'user-service' = 'java-advanced-user-service:local'
    'authentication-service' = 'java-advanced-authentication-service:local'
    'api-gateway' = 'java-advanced-api-gateway:local'
    'order-service' = 'order-service:local'
    'payment-service' = 'payment-service:local'
}
foreach ($repo in $images.Keys) {
    & docker build -t $images[$repo] "../$repo"
    if ($LASTEXITCODE -ne 0) { throw "Build failed: $repo" }
    & minikube -p minikube image load $images[$repo]
    if ($LASTEXITCODE -ne 0) { throw "Image load failed: $repo" }
}
