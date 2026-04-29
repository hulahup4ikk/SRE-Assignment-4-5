param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("break", "fix", "status")]
    [string]$Command
)

$ErrorActionPreference = "Stop"
$rootDir = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $rootDir ".env"
$backupFile = Join-Path $rootDir ".env.backup"

function Import-DotEnv {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Missing .env file. Copy .env.example to .env first."
    }

    Get-Content -LiteralPath $Path | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#")) {
            $pair = $line -split "=", 2
            if ($pair.Count -eq 2) {
                Set-Item -Path "Env:$($pair[0])" -Value $pair[1]
            }
        }
    }
}

function Set-DotEnvValue {
    param(
        [string]$Path,
        [string]$Key,
        [string]$Value
    )

    $content = Get-Content -LiteralPath $Path -Raw
    if ($content -match "(?m)^$([regex]::Escape($Key))=") {
        $updated = [regex]::Replace($content, "(?m)^$([regex]::Escape($Key))=.*$", "${Key}=${Value}")
    } else {
        $updated = "$content`r`n$Key=$Value`r`n"
    }
    Set-Content -LiteralPath $Path -Value $updated -NoNewline
}

function Get-BaseUrl {
    return "http://$env:APP_HOST`:$env:NGINX_PORT"
}

function Invoke-Compose {
    param([string[]]$Arguments)
    & docker compose @Arguments
}

function Break-Incident {
    Write-Output "INTRODUCING INCIDENT..."
    Copy-Item -LiteralPath $envFile -Destination $backupFile -Force
    Set-DotEnvValue -Path $envFile -Key "ORDER_DB_PORT" -Value $env:ORDER_DB_PORT_INCIDENT
    $env:ORDER_DB_PORT = $env:ORDER_DB_PORT_INCIDENT
    Invoke-Compose @("up", "-d", "--no-deps", "--force-recreate", "order-service")
    Write-Output "Incident introduced. ORDER_DB_PORT changed to $env:ORDER_DB_PORT_INCIDENT in .env."
}

function Fix-Incident {
    Write-Output "FIXING INCIDENT..."
    if (Test-Path -LiteralPath $backupFile) {
        Copy-Item -LiteralPath $backupFile -Destination $envFile -Force
        Remove-Item -LiteralPath $backupFile -Force
        Import-DotEnv -Path $envFile
    } else {
        Set-DotEnvValue -Path $envFile -Key "ORDER_DB_PORT" -Value $env:POSTGRES_CONTAINER_PORT
        $env:ORDER_DB_PORT = $env:POSTGRES_CONTAINER_PORT
    }
    Invoke-Compose @("up", "-d", "--no-deps", "--force-recreate", "order-service")
    Start-Sleep -Seconds 5
    Write-Output "Incident resolved. ORDER_DB_PORT restored in .env."
}

function Test-Health {
    param(
        [string]$Name,
        [string]$Path
    )

    try {
        $response = Invoke-WebRequest -Uri "$(Get-BaseUrl)$Path" -UseBasicParsing
        $status = [int]$response.StatusCode
    } catch {
        $status = [int]$_.Exception.Response.StatusCode.value__
    }

    if ($status -eq 200) {
        Write-Output "  ${Name}: HEALTHY"
    } else {
        Write-Output "  ${Name}: UNHEALTHY (HTTP $status)"
    }
}

function Show-Status {
    Write-Output "SYSTEM STATUS"
    Invoke-Compose @("ps")
    Write-Output ""
    Write-Output "Health Checks:"
    Test-Health "Auth Service" "/api/auth/health"
    Test-Health "Product Service" "/api/products/health"
    Test-Health "Order Service" "/api/orders/health"
    Test-Health "User Service" "/api/users/health"
    Test-Health "Chat Service" "/api/chat/health"
}

Import-DotEnv -Path $envFile

switch ($Command) {
    "break" { Break-Incident }
    "fix" { Fix-Incident }
    "status" { Show-Status }
}
