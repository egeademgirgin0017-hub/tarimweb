$base = if ($env:TOPRAK_URL) { $env:TOPRAK_URL } else { "http://127.0.0.1:5000" }
$devtoken = Read-Host "Cihaz device-token'ini gir"
$sicaklik = Read-Host "Sicaklik"
$nem = Read-Host "Hava nemi"
$toprak = Read-Host "Toprak nemi"
$isik = Read-Host "Isik seviyesi"

$body = @{
    temperature = [double]$sicaklik
    humidity = [double]$nem
    soil_moisture = [double]$toprak
    light = [double]$isik
} | ConvertTo-Json

try {
    $result = Invoke-RestMethod -Uri "$base/api/sensors/data" -Method Post -ContentType "application/json" -Headers @{ "device-token" = $devtoken } -Body $body
    Write-Host "Veri kaydedildi: $($result.message)"
} catch {
    Write-Host "Hata: $($_.Exception.Message)"
}

Read-Host "Cikmak icin Enter'a bas"