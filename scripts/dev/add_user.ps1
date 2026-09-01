$base = if ($env:TOPRAK_URL) { $env:TOPRAK_URL } else { "http://127.0.0.1:5000" }
$ad = Read-Host "Kullanici adi"
$email = Read-Host "Email"
$sifre = Read-Host "Sifre"

$body = @{ name = $ad; email = $email; password = $sifre } | ConvertTo-Json

try {
    $result = Invoke-RestMethod -Uri "$base/api/users/register" -Method Post -ContentType "application/json" -Body $body
    Write-Host "Kullanici eklendi. user_id: $($result.user_id)"
    Write-Host "IPUCU: simdi get_token.bat ile giris yapabilirsin."
} catch {
    Write-Host "Hata: $($_.Exception.Message)"
}

Read-Host "Cikmak icin Enter'a bas"