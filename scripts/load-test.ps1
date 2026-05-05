param(
    [int]$Concurrency = 0,
    [int]$RequestsPerWorker = 0,
    [int]$ProductId = 0
)

$ErrorActionPreference = "Stop"

$rootDir = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $rootDir ".env"

function Import-DotEnv {
    param([string]$Path)

    Get-Content -LiteralPath $Path | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#")) {
            return
        }

        $pair = $line -split "=", 2
        if ($pair.Count -eq 2) {
            Set-Item -Path "Env:$($pair[0].Trim())" -Value $pair[1].Trim()
        }
    }
}

if (-not (Test-Path -LiteralPath $envFile)) {
    throw "Missing .env file. Copy .env.example to .env first."
}

Import-DotEnv -Path $envFile

if ($Concurrency -le 0) {
    $Concurrency = [int]$env:LOAD_TEST_CONCURRENCY
}

if ($RequestsPerWorker -le 0) {
    $RequestsPerWorker = [int]$env:LOAD_TEST_REQUESTS_PER_WORKER
}

if ($ProductId -le 0) {
    $ProductId = [int]$env:LOAD_TEST_PRODUCT_ID
}

$baseUrl = "http://$env:APP_HOST`:$env:NGINX_PORT"
$suffix = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$username = "load$suffix"
$email = "load$suffix@example.com"
$password = $env:TEST_USER_PASSWORD

$registerBody = @{
    username = $username
    email = $email
    password = $password
} | ConvertTo-Json -Compress

$null = Invoke-RestMethod -Uri "$baseUrl/api/auth/register" -Method Post -Body $registerBody -ContentType "application/json"
$loginBody = @{ username = $username; password = $password } | ConvertTo-Json -Compress
$login = Invoke-RestMethod -Uri "$baseUrl/api/auth/login" -Method Post -Body $loginBody -ContentType "application/json"
$token = $login.access_token

if ([string]::IsNullOrWhiteSpace($token)) {
    throw "Failed to obtain load test token."
}

$jobBlock = {
    param($BaseUrl, $BearerToken, $Iterations, $TargetProductId)

    $headers = @{ Authorization = "Bearer $BearerToken" }
    $success = 0
    $failure = 0

    for ($i = 0; $i -lt $Iterations; $i++) {
        $orderBody = @{
            items = @(
                @{
                    product_id = $TargetProductId
                    quantity = 1
                }
            )
        } | ConvertTo-Json -Depth 5 -Compress

        try {
            Invoke-RestMethod -Uri "$BaseUrl/api/orders/orders" -Method Post -Body $orderBody -ContentType "application/json" -Headers $headers | Out-Null
            $success++
        } catch {
            $failure++
        }
    }

    [pscustomobject]@{
        Success = $success
        Failure = $failure
    }
}

Write-Output "Assignment 6 load test"
Write-Output "Base URL: $baseUrl"
Write-Output "Concurrency: $Concurrency"
Write-Output "Requests per worker: $RequestsPerWorker"
Write-Output "Target endpoint: POST /api/orders/orders"
Write-Output ""

$jobs = @()
$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

for ($worker = 0; $worker -lt $Concurrency; $worker++) {
    $jobs += Start-Job -ScriptBlock $jobBlock -ArgumentList $baseUrl, $token, $RequestsPerWorker, $ProductId
}

$results = Receive-Job -Job $jobs -Wait -AutoRemoveJob
$stopwatch.Stop()

$successTotal = ($results | Measure-Object -Property Success -Sum).Sum
$failureTotal = ($results | Measure-Object -Property Failure -Sum).Sum
$requestTotal = $successTotal + $failureTotal
$seconds = [Math]::Max($stopwatch.Elapsed.TotalSeconds, 1)
$rps = [Math]::Round($requestTotal / $seconds, 2)

Write-Output "Total requests: $requestTotal"
Write-Output "Successful requests: $successTotal"
Write-Output "Failed requests: $failureTotal"
Write-Output "Elapsed seconds: $([Math]::Round($stopwatch.Elapsed.TotalSeconds, 2))"
Write-Output "Approximate requests/sec: $rps"
Write-Output ""
Write-Output "Inspect Prometheus at http://$env:APP_HOST`:$env:PROMETHEUS_PORT and Grafana at http://$env:APP_HOST`:$env:GRAFANA_PORT during or after the run."

if ($failureTotal -gt 0) {
    exit 1
}
