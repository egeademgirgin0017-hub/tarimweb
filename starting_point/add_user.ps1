$ad = Read-Host "Kullanici adi"
$email = Read-Host "Email"
$sifre = Read-Host "Sifre"

$body = @{ name = $ad; email = $email; password = $sifre } | ConvertTo-Json

try {
    $result = Invoke-RestMethod -Uri "http://127.0.0.1:5000/api/users/register" -Method Post -ContentType "application/json" -Body $body
    Write-Host "Kullanici eklendi. user_id: $($result.user_id)"
} catch {
    Write-Host "Hata: $_"
}

Read-Host "Devam etmek icin Enter'a bas"
