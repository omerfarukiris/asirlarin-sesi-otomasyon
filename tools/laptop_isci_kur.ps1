# Laptop iscisi: Blender cekimlerini bu bilgisayarda yapar. Once laptop_kur.ps1 calismis olmali.
# Guncellemek icin ayni satiri yeniden calistir. Kaldirmak icin: Baslangic klasorundeki asirlar_isci.cmd dosyasini sil.
# Yalniz ASCII.
$ErrorActionPreference = 'Continue'
$Kok = Join-Path $env:USERPROFILE 'asirlar'
$Kod = Join-Path $Kok 'kod'
function Yollar { $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') }
Yollar
if (-not (Test-Path (Join-Path $Kod '.git'))) { Write-Host 'HATA: once laptop_kur.ps1 calistirilmali'; return }

# 1) GitHub CLI ve giris (kodu sen girersin)
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    winget install --id GitHub.cli -e --source winget --silent --accept-package-agreements --accept-source-agreements
    Yollar
}
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { Write-Host 'HATA: GitHub CLI kurulamadi'; return }
gh auth status --hostname github.com 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { gh auth login --hostname github.com --git-protocol https --web }
gh auth status --hostname github.com 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Host 'HATA: GitHub girisi tamamlanmadi'; return }
$izin = gh api repos/omerfarukiris/asirlarin-sesi-otomasyon --jq .permissions.push
if ($izin -ne 'true') { Write-Host 'HATA: bu GitHub hesabinin depoya yazma izni yok (omerfarukiris ile gir)'; return }
Write-Host 'TAMAM: GitHub'

# 2) Kod ve Python paketleri
git -C $Kod pull --ff-only
if ($LASTEXITCODE -ne 0) { Write-Host 'HATA: kod guncellenemedi'; return }
$Ortam = Join-Path $Kok 'ortam'
$Py = Join-Path $Ortam 'Scripts\python.exe'
if (-not (Test-Path $Py)) {
    $ana = @((Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'), (Join-Path $env:ProgramFiles 'Python312\python.exe')) |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $ana) { Write-Host 'HATA: Python 3.12 bulunamadi'; return }
    & $ana -m venv $Ortam
}
& $Py -m pip install -q --disable-pip-version-check numpy opencv-python-headless cryptography
& $Py -c 'import cv2, numpy, cryptography'
if ($LASTEXITCODE -ne 0) { Write-Host 'HATA: Python paketleri kurulamadi'; return }
Write-Host 'TAMAM: kod ve paketler'

# 3) Oturum acilinca kucuk pencerede baslar
$Cmd = Join-Path ([Environment]::GetFolderPath('Startup')) 'asirlar_isci.cmd'
Set-Content -Path $Cmd -Encoding ASCII -Value @(
    '@echo off',
    'title Asirlarin Sesi iscisi',
    'cd /d "%USERPROFILE%\asirlar\kod"',
    '"%USERPROFILE%\asirlar\ortam\Scripts\python.exe" -m media.laptop',
    'pause')
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*-m media.laptop*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
explorer.exe $Cmd
Write-Host 'TAMAM: isci yeni pencerede acildi. Orada HAZIR yazisini gorunce buraya haber ver.'
