if (-not (Test-Path "token.txt")) {
    Write-Host "Once get_token.bat calistirip giris yapmalisin."
    Read-Host "Devam etmek icin Enter'a bas"
    exit
}

$token = Get-Content "token.txt" -Raw

$ad = Read-Host "Cihaz adi"
$konum = Read-Host "Konum"

$body = @{ device_name = $ad; location = $konum } | ConvertTo-Json

try {
    $result = Invoke-RestMethod -Uri "http://127.0.0.1:5000/api/devices/register" -Method Post -ContentType "application/json" -Headers @{ "Authorization" = "Bearer $token" } -Body $body
    Write-Host "Cihaz eklendi. device_id: $($result.device_id)"
    Write-Host "device_token: $($result.device_token)"
} catch {
    Write-Host "Hata: $_"
}

Read-Host "Devam etmek icin Enter'a bas"