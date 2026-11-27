# phonebox-ios-bridge — proxy'yi arka planda (gizli pencerede) başlatır.
#
# Çalıştırma:  powershell -ExecutionPolicy Bypass -File scripts\start-background.ps1

$ProxyDir  = Split-Path -Parent $PSScriptRoot
$ProxyFile = Join-Path $ProxyDir "proxy\proxy.py"

foreach ($cmd in @("python", "py")) {
    try {
        $null = & $cmd --version 2>$null
        if ($LASTEXITCODE -eq 0) { $Python = $cmd; break }
    } catch { }
}
if (-not $Python) {
    Write-Host "[HATA] Python bulunamadı." -ForegroundColor Red
    exit 1
}

$existing = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*proxy.py*" }
if ($existing) {
    Write-Host "Proxy zaten çalışıyor (PID: $($existing.ProcessId -join ', '))." -ForegroundColor Green
    exit 0
}

Start-Process -FilePath $Python -ArgumentList "`"$ProxyFile`"" -WorkingDirectory (Join-Path $ProxyDir "proxy") -WindowStyle Hidden
Write-Host "Proxy arka planda başlatıldı." -ForegroundColor Green
