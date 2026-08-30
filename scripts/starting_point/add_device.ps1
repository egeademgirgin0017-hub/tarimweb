$base = if ($env:TOPRAK_URL) { $env:TOPRAK_URL } else { "http://127.0.0.1:5000" }
if (-not (Test-Path "token.txt")) {
    Write-Host "Once get_token.bat calistirip giris yapmalisin."
    Read-Host "Cikmak icin Enter'a bas"
    exit
}

$token = Get-Content "token.txt" -Raw
$ad = Read-Host "Cihaz adi"
$konum = Read-Host "Konum"

$body = @{ device_name = $ad; location = $konum } | ConvertTo-Json

try {
    $result = Invoke-RestMethod -Uri "$base/api/devices/register" -Method Post -ContentType "application/json" -Headers @{ "Authorization" = "Bearer $token" } -Body $body
    Write-Host "Cihaz eklendi. device_id: $($result.device_id)"
    Write-Host "device_token: $($result.device_token)"
    Write-Host "IPUCU: device_token'i add_sensor_data.bat'da kullanacaksin."
} catch {
    Write-Host "Hata: $($_.Exception.Message)"
}

Read-Host "Cikmak icin Enter'a bas"