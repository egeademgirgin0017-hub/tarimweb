$base = if ($env:TOPRAK_URL) { $env:TOPRAK_URL } else { "http://127.0.0.1:5000" }
if (-not (Test-Path "token.txt")) {
    Write-Host "Once get_token.bat calistirip giris yapmalisin."
    Read-Host "Cikmak icin Enter'a bas"
    exit
}

$token = Get-Content "token.txt" -Raw
$ad = Read-Host "Tarla adi"
$sehir = Read-Host "Sehir"
$ilce = Read-Host "Ilce"

$body = @{ name = $ad; city = $sehir; district = $ilce } | ConvertTo-Json

try {
    $result = Invoke-RestMethod -Uri "$base/api/farms" -Method Post -ContentType "application/json" -Headers @{ "Authorization" = "Bearer $token" } -Body $body
    Write-Host "Tarla eklendi. farm_id: $($result.farm_id)"
} catch {
    Write-Host "Hata: $($_.Exception.Message)"
}

Read-Host "Cikmak icin Enter'a bas"