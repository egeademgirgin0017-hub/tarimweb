$email = Read-Host "Email adresini gir"
$sifre = Read-Host "Sifreyi gir"

$body = @{ email = $email; password = $sifre } | ConvertTo-Json

try {
    $result = Invoke-RestMethod -Uri "http://127.0.0.1:5000/api/authentication/login" -Method Post -ContentType "application/json" -Body $body
    $result.token | Out-File -FilePath "token.txt" -Encoding ascii -NoNewline
    Write-Host "Token kaydedildi: token.txt"
} catch {
    Write-Host "Hata: $_"
}

Read-Host "Devam etmek icin Enter'a bas"