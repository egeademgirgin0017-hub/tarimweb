# TOPRAK - tek komutla ayaga kaldirma (Windows / PowerShell)
#   powershell -ExecutionPolicy Bypass -File scripts/start_toprak.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/start_toprak.ps1 -Port 5000 -Mode e2e
#
# Parametreler:
#   -Port   Sunucunun dinleyecegi port (varsayilan 8090).
#   -Mode   prod  = sunucu + ngrok tuneli + yerel/LAN/public dogrulama (varsayilan)
#           e2e   = sunucu + yerel /health dogrulama; ngrok ATLANIR.
#                   E2E/CI tarafinda sunucuyu BASE_URL=http://localhost:PORT ile
#                   ayaga kaldirmak icin kullanilir (E2E_BASE_URL ile eslesmeli).
#
# Yaptigi isler:
#   1) Portu isgal eden BAYAT docker container'ini durdurur (varsa)
#   2) Flask + SocketIO sunucusunu arka planda baslatir (unbuffered)
#   3) /health yesil olana kadar bekler (en fazla 60 sn)
#   4) (yalnizca prod) ngrok tunelini SABIT domain ile baslatir
#   5) hem yerel hem public /api/health'i dogrular ve ozet yazar
#
# Cikti: kod DEGISTIRMEZ, yalnizca surec baslatir/durdurur.

param(
    [int]$Port = 8090,
    [ValidateSet('prod', 'e2e')]
    [string]$Mode = 'prod'
)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$domain = $null
$line = (Select-String -Path .env -Pattern '^NGROK_DOMAIN=' | Select-Object -First 1)
if ($line) { $domain = $line.Line.Trim() -replace '^NGROK_DOMAIN=', '' }
if (-not $domain) { $domain = 'drilling-pavilion-badass.ngrok-free.dev' }

function Test-Health([string]$url, [int]$timeout = 10) {
    try {
        $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec $timeout -Headers @{ 'ngrok-skip-browser-warning' = '1' }
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

Write-Output ("== 1) Port sahibi kontrol (port {0}, mod {1}) ==" -f $Port, $Mode)
$owners = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
foreach ($pid_ in $owners) {
    $proc = Get-Process -Id $pid_ -ErrorAction SilentlyContinue
    if ($proc -and $proc.ProcessName -ne 'python') {
        Write-Output ("   {0} (pid={1}) portu tutuyor -> durduruluyor" -f $proc.ProcessName, $pid_)
        if ($proc.ProcessName -eq 'com.docker.backend') {
            $stale = docker ps --filter ("publish={0}" -f $Port) --format '{{.Names}}' 2>$null
            foreach ($c in $stale) { Write-Output ("   bayat container durduruluyor: {0}" -f $c); docker stop $c | Out-Null }
        } else {
            Stop-Process -Id $pid_ -Force -ErrorAction SilentlyContinue
        }
    }
}

Write-Output '== 2) Uygulama baslatiliyor =='
$appUp = Test-Health ("http://127.0.0.1:{0}/health" -f $Port)
if ($appUp) {
    Write-Output '   zaten calisiyor, yeniden baslatilmadi'
} else {
    New-Item -ItemType Directory -Force -Path logs | Out-Null
    # -u (unbuffered): werkzeug "Running on" banner'i ANINDA logs/boot.err'a
    # duser; aksi halde buffer'da takili kalir ve startup dogrulamasi yaniltici
    # olur (log "Serving Flask app"da doner, "Running on" hic gorunmez).
    # FLASK_PORT/FLASK_DEBUG: wsgi.py bu env'leri okur; debug=false ile
    # allow_unsafe_werkzeug=True (yerel dev sunucusu) gerekir.
    #
    # NOT (PS 5.1 uyumluluk): Start-Process -Environment yalnizca PowerShell
    # 7.1+'te var; Windows PowerShell 5.1'de PARAMETRE YOK ve betik sessizce
    # duruyor. Bu yuzden env degiskenleri mevcut oturuma yazilip child'a
    # miras olarak gecirilir (5.1 + 7.x'te de calisir).
    $env:FLASK_PORT = "$Port"
    $env:FLASK_DEBUG = 'false'
    Start-Process -FilePath 'python' -ArgumentList '-u', 'wsgi.py' -WindowStyle Hidden `
        -RedirectStandardOutput ("logs/boot-{0}.log" -f $Port) `
        -RedirectStandardError ("logs/boot-{0}.err" -f $Port)
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 2
        if (Test-Health ("http://127.0.0.1:{0}/health" -f $Port) 5) { break }
    }
}

if ($Mode -eq 'e2e') {
    # E2E modu: ngrok/LAN/public gereksiz; yalnizca yerel sunucu dogrulanir.
    # E2E_BASE_URL=http://localhost:{PORT} ile eslesir; testler bu adresten baglanir.
    Write-Output '== 3) E2E dogrulamasi (ngrok atlandi) =='
    $local = Test-Health ("http://127.0.0.1:{0}/api/health" -f $Port) 15
    Write-Output ("   yerel  : {0}" -f $(if ($local) { 'OK' } else { 'BASARISIZ' }))
    Write-Output ''
    Write-Output ("E2E base: http://localhost:{0}" -f $Port)
    Write-Output ("Ornek   : `$env:E2E_BASE_URL='http://localhost:{0}'; pytest tests/test_e2e.py -v -m e2e" -f $Port)
    if (-not $local) {
        Write-Output ("UYARI: sunucu ayaga kalkmadi. logs/boot-{0}.err inceleyin." -f $Port)
        exit 1
    }
    exit 0
}

Write-Output '== 3) ngrok tuneli =='
Get-Process ngrok -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Start-Process -FilePath 'ngrok' -WindowStyle Hidden `
    -ArgumentList 'http', ("http://127.0.0.1:{0}" -f $Port), "--domain=$domain", '--log=logs/ngrok.log', '--log-format=json'
Start-Sleep -Seconds 6

Write-Output '== 4) Dogrulama =='
$local = Test-Health ("http://127.0.0.1:{0}/api/health" -f $Port) 15
$lan = Test-Health ("http://{0}:{1}/api/health" -f (Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -like '192.168.*' } | Select-Object -First 1 -ExpandProperty IPAddress), $Port) 15
$public = Test-Health ("https://{0}/api/health" -f $domain) 25

Write-Output ("   yerel  : {0}" -f $(if ($local) { 'OK' } else { 'BASARISIZ' }))
Write-Output ("   LAN    : {0}" -f $(if ($lan) { 'OK' } else { 'BASARISIZ' }))
Write-Output ("   public : {0}" -f $(if ($public) { 'OK' } else { 'BASARISIZ' }))
Write-Output ''
Write-Output ("Yerel   : http://localhost:{0}" -f $Port)
Write-Output ("Public  : https://{0}" -f $domain)
Write-Output ("API docs: https://{0}/apidocs/index.html" -f $domain)
if (-not ($local -and $public)) {
    Write-Output 'UYARI: bazi kontroller basarisiz. logs/boot.err ve logs/ngrok.log inceleyin.'
    exit 1
}
