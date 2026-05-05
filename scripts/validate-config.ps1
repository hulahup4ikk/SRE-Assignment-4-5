$ErrorActionPreference = "Stop"

$rootDir = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $rootDir ".env"
$exampleEnvFile = Join-Path $rootDir ".env.example"
$terraformExample = Join-Path $rootDir "terraform\\terraform.tfvars.example"
$requiredKeys = @(
    "APP_HOST",
    "NGINX_PORT",
    "PROMETHEUS_PORT",
    "GRAFANA_PORT",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
    "AUTH_SECRET_KEY",
    "USER_SERVICE_URL",
    "USER_SERVICE_INTERNAL_TOKEN",
    "AUTH_SERVICE_URL",
    "PRODUCT_SERVICE_URL",
    "ORDER_DB_HOST",
    "ORDER_DB_PORT",
    "ORDER_DB_PORT_INCIDENT",
    "ORDER_DB_NAME",
    "ORDER_DB_USER",
    "ORDER_DB_PASSWORD",
    "USER_DB_HOST",
    "USER_DB_PORT",
    "USER_DB_NAME",
    "USER_DB_USER",
    "USER_DB_PASSWORD",
    "CHAT_DB_HOST",
    "CHAT_DB_PORT",
    "CHAT_DB_NAME",
    "CHAT_DB_USER",
    "CHAT_DB_PASSWORD",
    "GF_SECURITY_ADMIN_USER",
    "GF_SECURITY_ADMIN_PASSWORD",
    "TEST_USER_PASSWORD",
    "LOAD_TEST_CONCURRENCY",
    "LOAD_TEST_REQUESTS_PER_WORKER",
    "LOAD_TEST_PRODUCT_ID"
)

function Import-DotEnv {
    param([string]$Path)

    $values = @{}
    Get-Content -LiteralPath $Path | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#")) {
            return
        }

        $pair = $line -split "=", 2
        if ($pair.Count -ne 2) {
            return
        }

        $key = $pair[0].Trim()
        $value = $pair[1].Trim()
        $values[$key] = $value
        Set-Item -Path "Env:$key" -Value $value
    }

    return $values
}

function Test-Key {
    param(
        [hashtable]$Values,
        [string]$Key
    )

    return $Values.ContainsKey($Key) -and -not [string]::IsNullOrWhiteSpace($Values[$Key])
}

if (-not (Test-Path -LiteralPath $envFile)) {
    throw "Missing .env file. Copy .env.example to .env first."
}

$values = Import-DotEnv -Path $envFile
$failures = 0

Write-Output "Assignment 6 configuration validation"
Write-Output ""

foreach ($key in $requiredKeys) {
    if (Test-Key -Values $values -Key $key) {
        Write-Output "PASS $key"
    } else {
        Write-Output "FAIL missing or empty: $key"
        $failures++
    }
}

if ($values["ORDER_DB_PORT"] -eq $values["ORDER_DB_PORT_INCIDENT"]) {
    Write-Output "FAIL ORDER_DB_PORT matches ORDER_DB_PORT_INCIDENT; incident configuration is still active."
    $failures++
} else {
    Write-Output "PASS ORDER_DB_PORT differs from incident port"
}

if (Test-Path -LiteralPath $exampleEnvFile) {
    Write-Output "PASS .env.example present"
} else {
    Write-Output "FAIL .env.example missing"
    $failures++
}

if (Test-Path -LiteralPath $terraformExample) {
    Write-Output "PASS terraform.tfvars.example present"
} else {
    Write-Output "FAIL terraform.tfvars.example missing"
    $failures++
}

try {
    docker compose -f (Join-Path $rootDir "docker-compose.yml") config --quiet
    Write-Output "PASS docker compose config"
} catch {
    Write-Output "FAIL docker compose config"
    Write-Output $_.Exception.Message
    $failures++
}

Write-Output ""
Write-Output "Validation failures: $failures"
exit $failures
