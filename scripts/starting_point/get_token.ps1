$base = if ($env:TOPRAK_URL) { $env:TOPRAK_URL } else { "http://127.0.0.1:5000" }
$email = Read-Host "Email adresini gir"
$sifre = Read-Host "Sifreyi gir"

$body = @{ email = $email; password = $sifre } | ConvertTo-Json

try {
    $result = Invoke-RestMethod -Uri "$base/api/authentication/login" -Method Post -ContentType "application/json" -Body $body
    $result.token | Out-File -FilePath "token.txt" -Encoding ascii -NoNewline
    Write-Host "Token kaydedildi: token.txt (artik add_farm, add_device vb. kullanabilirsin)"
} catch {
    Write-Host "Hata: $($_.Exception.Message)"
}

Read-Host "Cikmak icin Enter'a bas"