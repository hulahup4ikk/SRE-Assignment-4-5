$ErrorActionPreference = "Stop"

$rootDir = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $rootDir ".env"
$failed = 0
$passed = 0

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

function Get-BaseUrl {
    return "http://$env:APP_HOST`:$env:NGINX_PORT"
}

function Test-Endpoint {
    param(
        [string]$Name,
        [string]$Url,
        [int]$ExpectedStatus
    )

    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing
        $status = [int]$response.StatusCode
    } catch {
        $status = [int]$_.Exception.Response.StatusCode.value__
    }

    if ($status -eq $ExpectedStatus) {
        Write-Output "PASS $Name ($status)"
        $script:passed++
    } else {
        Write-Output "FAIL $Name expected $ExpectedStatus got $status"
        $script:failed++
    }
}

function Assert-True {
    param(
        [string]$Name,
        [bool]$Condition
    )

    if ($Condition) {
        Write-Output "PASS $Name"
        $script:passed++
    } else {
        Write-Output "FAIL $Name"
        $script:failed++
    }
}

Import-DotEnv -Path $envFile
$baseUrl = Get-BaseUrl

Write-Output "Integration Test Suite"
Write-Output ""

Test-Endpoint "Gateway" "$baseUrl/health" 200
Test-Endpoint "Auth Service" "$baseUrl/api/auth/health" 200
Test-Endpoint "Product Service" "$baseUrl/api/products/health" 200
Test-Endpoint "Order Service" "$baseUrl/api/orders/health" 200
Test-Endpoint "User Service" "$baseUrl/api/users/health" 200
Test-Endpoint "Chat Service" "$baseUrl/api/chat/health" 200
Test-Endpoint "Product List" "$baseUrl/api/products/products" 200
Test-Endpoint "User List" "$baseUrl/api/users/users" 200
Test-Endpoint "Internal Username Lookup Is Not Public" "$baseUrl/api/users/by-username/demo-user" 404

$suffix = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$senderUsername = "sender$suffix"
$senderEmail = "sender$suffix@example.com"
$receiverUsername = "receiver$suffix"
$receiverEmail = "receiver$suffix@example.com"
$password = $env:TEST_USER_PASSWORD

$senderRegisterBody = @{
    username = $senderUsername
    email = $senderEmail
    password = $password
} | ConvertTo-Json -Compress

$senderRegister = Invoke-RestMethod -Uri "$baseUrl/api/auth/register" -Method Post -Body $senderRegisterBody -ContentType "application/json"
Assert-True "Sender registration token returned" ([string]::IsNullOrWhiteSpace($senderRegister.access_token) -eq $false)
Assert-True "Sender registration returned user payload" ($null -ne $senderRegister.user -and $senderRegister.user.username -eq $senderUsername -and $senderRegister.user.email -eq $senderEmail)

$receiverRegisterBody = @{
    username = $receiverUsername
    email = $receiverEmail
    password = $password
} | ConvertTo-Json -Compress

$receiverRegister = Invoke-RestMethod -Uri "$baseUrl/api/auth/register" -Method Post -Body $receiverRegisterBody -ContentType "application/json"
Assert-True "Receiver registration returned user payload" ($null -ne $receiverRegister.user -and $receiverRegister.user.username -eq $receiverUsername -and $receiverRegister.user.email -eq $receiverEmail)

$loginBody = @{ username = $senderUsername; password = $password } | ConvertTo-Json -Compress
$login = Invoke-RestMethod -Uri "$baseUrl/api/auth/login" -Method Post -Body $loginBody -ContentType "application/json"
Assert-True "Login token returned" ([string]::IsNullOrWhiteSpace($login.access_token) -eq $false)

$unauthorizedOrderStatus = 0
try {
    Invoke-RestMethod -Uri "$baseUrl/api/orders/orders" -Method Post -Body '{"items":[{"product_id":1,"quantity":1}]}' -ContentType "application/json" | Out-Null
} catch {
    $unauthorizedOrderStatus = [int]$_.Exception.Response.StatusCode.value__
}
Assert-True "Unauthorized order is rejected" ($unauthorizedOrderStatus -in @(401, 403))

$orderHeaders = @{ Authorization = "Bearer $($login.access_token)" }
$orderBody = @{
    items = @(
        @{
            product_id = 1
            quantity = 1
        }
    )
} | ConvertTo-Json -Depth 5 -Compress
$order = Invoke-RestMethod -Uri "$baseUrl/api/orders/orders" -Method Post -Body $orderBody -ContentType "application/json" -Headers $orderHeaders
if ($order.orders.Count -ge 1) {
    Write-Output "PASS Order created"
    $passed++
} else {
    Write-Output "FAIL Order not created"
    $failed++
}

$chatHeaders = $orderHeaders
$messageBody = @{ receiver_id = $receiverRegister.user.id; content = "PowerShell integration test" } | ConvertTo-Json -Compress
$message = Invoke-RestMethod -Uri "$baseUrl/api/chat/messages" -Method Post -Body $messageBody -ContentType "application/json" -Headers $chatHeaders
if ($message.id) {
    Write-Output "PASS Message sent"
    $passed++
} else {
    Write-Output "FAIL Message not sent"
    $failed++
}

$conversation = Invoke-RestMethod -Uri "$baseUrl/api/chat/conversations/$($senderRegister.user.id)/$($receiverRegister.user.id)" -Headers $chatHeaders
Assert-True "Conversation history returned" ($null -ne $conversation.messages -and $conversation.messages.Count -ge 1)

Write-Output ""
Write-Output "Results: $passed passed, $failed failed"
exit $failed
