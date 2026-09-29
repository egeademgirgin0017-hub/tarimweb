# TOPRAK - tek komutla ayaga kaldirma (Windows / PowerShell)
#   powershell -ExecutionPolicy Bypass -File scripts/start_toprak.ps1
#
# Yaptigi isler:
#   1) 8090 portunu isgal eden BAYAT docker container'ini durdurur (varsa)
#   2) Flask + SocketIO sunucusunu 0.0.0.0:8090 uzerinde arka planda baslatir
#   3) /health yesil olana kadar bekler (en fazla 60 sn)
#   4) ngrok tunelini SABIT domain ile baslatir
#   5) hem yerel hem public /api/health'i dogrular ve ozet yazar
#
# Cikti: kod DEGISTIRMEZ, yalnizca surec baslatir/durdurur.

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$domain = $null
$line = (Select-String -Path .env -Pattern '^NGROK_DOMAIN=' | Select-Object -First 1)
if ($line) { $domain = $line.Line.Trim() -replace '^NGROK_DOMAIN=', '' }
if (-not $domain) { $domain = 'drilling-pavilion-badass.ngrok-free.dev' }
$port = 8090

function Test-Health([string]$url, [int]$timeout = 10) {
    try {
        $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec $timeout -Headers @{ 'ngrok-skip-browser-warning' = '1' }
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

Write-Output '== 1) Port sahibi kontrol =='
$owners = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
foreach ($pid_ in $owners) {
    $proc = Get-Process -Id $pid_ -ErrorAction SilentlyContinue
    if ($proc -and $proc.ProcessName -ne 'python') {
        Write-Output ("   {0} (pid={1}) portu tutuyor -> durduruluyor" -f $proc.ProcessName, $pid_)
        if ($proc.ProcessName -eq 'com.docker.backend') {
            $stale = docker ps --filter 'publish=8090' --format '{{.Names}}' 2>$null
            foreach ($c in $stale) { Write-Output ("   bayat container durduruluyor: {0}" -f $c); docker stop $c | Out-Null }
        } else {
            Stop-Process -Id $pid_ -Force -ErrorAction SilentlyContinue
        }
    }
}

Write-Output '== 2) Uygulama baslatiliyor =='
$appUp = Test-Health ("http://127.0.0.1:{0}/health" -f $port)
if ($appUp) {
    Write-Output '   zaten calisiyor, yeniden baslatilmadi'
} else {
    New-Item -ItemType Directory -Force -Path logs | Out-Null
    Start-Process -FilePath 'python' -ArgumentList 'wsgi.py' -WindowStyle Hidden `
        -RedirectStandardOutput 'logs/boot.log' -RedirectStandardError 'logs/boot.err'
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 2
        if (Test-Health ("http://127.0.0.1:{0}/health" -f $port) 5) { break }
    }
}

Write-Output '== 3) ngrok tuneli =='
Get-Process ngrok -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Start-Process -FilePath 'ngrok' -WindowStyle Hidden `
    -ArgumentList 'http', ("http://127.0.0.1:{0}" -f $port), "--domain=$domain", '--log=logs/ngrok.log', '--log-format=json'
Start-Sleep -Seconds 6

Write-Output '== 4) Dogrulama =='
$local = Test-Health ("http://127.0.0.1:{0}/api/health" -f $port) 15
$lan = Test-Health ("http://{0}:{1}/api/health" -f (Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -like '192.168.*' } | Select-Object -First 1 -ExpandProperty IPAddress), $port) 15
$public = Test-Health ("https://{0}/api/health" -f $domain) 25

Write-Output ("   yerel  : {0}" -f $(if ($local) { 'OK' } else { 'BASARISIZ' }))
Write-Output ("   LAN    : {0}" -f $(if ($lan) { 'OK' } else { 'BASARISIZ' }))
Write-Output ("   public : {0}" -f $(if ($public) { 'OK' } else { 'BASARISIZ' }))
Write-Output ''
Write-Output ("Yerel   : http://localhost:{0}" -f $port)
Write-Output ("Public  : https://{0}" -f $domain)
Write-Output ("API docs: https://{0}/apidocs/index.html" -f $domain)
if (-not ($local -and $public)) {
    Write-Output 'UYARI: bazi kontroller basarisiz. logs/boot.err ve logs/ngrok.log inceleyin.'
    exit 1
}
