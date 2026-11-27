# phonebox-ios-bridge — Windows kurulum + başlangıç betiği
#
# Yaptıkları:
#   1) Python kontrolü (3.8+)
#   2) aiohttp bağımlılığını kurar
#   3) proxy/config.json yoksa config.example.json'dan üretir
#   4) Windows Güvenlik Duvarı'na 8766 için izin kuralı ekler (yönetici gerektirir)
#   5) Proxy'yi arka planda başlatır
#   6) İstersen oturum açılışında otomatik başlatma kısayolu ekler
#   7) iPhone'a yazılacak URL'yi ekrana basar
#
# Çalıştırma:  powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#              (veya Explorer'da sağ tık -> "Run with PowerShell")

$ErrorActionPreference = "Stop"

$ProxyDir  = Split-Path -Parent $PSScriptRoot
$ProxyFile = Join-Path $ProxyDir "proxy\proxy.py"
$ConfigFile    = Join-Path $ProxyDir "proxy\config.json"
$ConfigExample = Join-Path $ProxyDir "proxy\config.example.json"
$Requirements  = Join-Path $ProxyDir "proxy\requirements.txt"

Write-Host ""
Write-Host "=== phonebox-ios-bridge kurulumu ===" -ForegroundColor Cyan

# ---------------------------------------------------------------- 1) Python kontrolü
function Get-Python {
    foreach ($cmd in @("python", "py")) {
        try {
            $v = & $cmd --version 2>$null
            if ($LASTEXITCODE -eq 0) { return $cmd }
        } catch { }
    }
    return $null
}

$Python = Get-Python
if (-not $Python) {
    Write-Host "[HATA] Python bulunamadı." -ForegroundColor Red
    Write-Host "       https://www.python.org/downloads/ adresinden kurun ve 'Add Python to PATH' seçeneğini işaretleyin."
    exit 1
}
Write-Host "[1/7] Python bulundu: $(& $Python --version 2>&1)" -ForegroundColor Green

# ---------------------------------------------------------------- 2) Bağımlılık
Write-Host "[2/7] aiohttp kuruluyor..." -ForegroundColor Yellow
& $Python -m pip install --upgrade aiohttp
if ($LASTEXITCODE -ne 0) {
    Write-Host "[HATA] aiohttp kurulamadı." -ForegroundColor Red
    exit 1
}

# ---------------------------------------------------------------- 3) Config üret
Write-Host "[3/7] Yapılandırma hazırlanıyor..." -ForegroundColor Yellow
if (-not (Test-Path $ConfigFile)) {
    Copy-Item $ConfigExample $ConfigFile
    Write-Host "       proxy\config.json oluşturuldu (varsayılan ayarlar)." -ForegroundColor Green
} else {
    Write-Host "       proxy\config.json zaten var; dokunulmadı." -ForegroundColor Green
}

# ---------------------------------------------------------------- 4) Güvenlik duvarı
Write-Host "[4/7] Güvenlik duvarı kuralı..." -ForegroundColor Yellow
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
            ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$port = 8766
if (Test-Path $ConfigFile) {
    try { $port = (Get-Content $ConfigFile -Raw | ConvertFrom-Json).port } catch { }
}

if ($isAdmin) {
    $rule = Get-NetFirewallRule -DisplayName "phonebox-ios-bridge" -ErrorAction SilentlyContinue
    if (-not $rule) {
        New-NetFirewallRule -DisplayName "phonebox-ios-bridge" `
            -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow | Out-Null
        Write-Host "       $port portu için gelen bağlantılara izin verildi." -ForegroundColor Green
    } else {
        Write-Host "       Kural zaten var." -ForegroundColor Green
    }
} else {
    Write-Host "       [UYARI] Yönetici değilsiniz; güvenlik duvarı kuralı ATLANDI." -ForegroundColor DarkYellow
    Write-Host "               Yönetici PowerShell'de şunu çalıştırın:" -ForegroundColor DarkYellow
    Write-Host "               New-NetFirewallRule -DisplayName 'phonebox-ios-bridge' -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow"
}

# ---------------------------------------------------------------- 5) Arka planda başlat
Write-Host "[5/7] Proxy arka planda başlatılıyor..." -ForegroundColor Yellow
$existing = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*proxy.py*" }
if ($existing) {
    Write-Host "       Zaten çalışıyor (PID: $($existing.ProcessId -join ', '))." -ForegroundColor Green
} else {
    Start-Process -FilePath $Python -ArgumentList "`"$ProxyFile`"" -WorkingDirectory (Join-Path $ProxyDir "proxy") -WindowStyle Hidden
    Start-Sleep -Seconds 2
    Write-Host "       Başlatıldı." -ForegroundColor Green
}

# ---------------------------------------------------------------- 6) Otomatik başlatma
Write-Host "[6/7] Otomatik başlatma (oturum açılışında)..." -ForegroundColor Yellow
$startupDir = [Environment]::GetFolderPath("Startup")
$shortcut = Join-Path $startupDir "phonebox-ios-bridge.lnk"
$wsh = New-Object -ComObject WScript.Shell
$sc = $wsh.CreateShortcut($shortcut)
$sc.TargetPath = $Python
$sc.Arguments = "`"$ProxyFile`""
$sc.WorkingDirectory = Join-Path $ProxyDir "proxy"
$sc.Description = "PhoneBox iOS bridge proxy"
$sc.Save()
Write-Host "       Kısayol eklendi: $shortcut" -ForegroundColor Green

# ---------------------------------------------------------------- 7) URL mesajı
$ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
       Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
       Select-Object -First 1).IPAddress
if (-not $ip) { $ip = "<PC-IP>" }

Write-Host ""
Write-Host "=== Kurulum tamam ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "  iPhone'da Safari ile şu adresi aç:" -ForegroundColor White
Write-Host "      http://$ip`:$port/" -ForegroundColor Green
Write-Host ""
Write-Host "  Tam ekran PWA için: Paylaş (Share) -> Add to Home Screen" -ForegroundColor White
Write-Host "  (Ayarlar görünümü: '/'  |  Panel görünümü: '/panel/')" -ForegroundColor DarkGray
Write-Host ""
