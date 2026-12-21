# Laptop (Windows 11, RTX 4070) kurulumu. Tekrar calistirilabilir: biteni atlar, yarim indirmeye devam eder.
# Yalniz ASCII: PowerShell 5.1 Turkce harfleri bozmasin.
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$Kok = Join-Path $env:USERPROFILE 'asirlar'
$Model = Join-Path $Kok 'sdcpp'
$Rapor = Join-Path $Kok 'rapor.txt'
New-Item -ItemType Directory -Force -Path $Kok, $Model | Out-Null
Set-Content -Path $Rapor -Value ("Kurulum raporu " + (Get-Date -Format 'yyyy-MM-dd HH:mm')) -Encoding ASCII

function Yaz([string]$m) { Write-Host $m; Add-Content -Path $Rapor -Value $m -Encoding ASCII }

function Indir([string]$url, [string]$hedef) {
    if (Test-Path $hedef) { return $true }
    $ad = Split-Path $hedef -Leaf
    $gecici = "$hedef.part"
    Write-Host "Indiriliyor: $ad"
    for ($i = 0; $i -lt 6; $i++) {
        & curl.exe -fL --retry 5 -C - -o $gecici $url | Out-Host
        if ($LASTEXITCODE -eq 0) { Move-Item -Force $gecici $hedef; return $true }
        Start-Sleep -Seconds 5
    }
    Yaz "HATA: $ad indirilemedi"
    return $false
}

# 0) Disk
$bos = [math]::Round((Get-PSDrive -Name $env:SystemDrive.Substring(0, 1)).Free / 1GB)
Yaz "Bos disk: $bos GB"
if ($bos -lt 30) { Yaz 'HATA: en az 30 GB bos yer gerekli, kurulum durdu.'; return }

# 1) Programlar (lisans sartlari kabul edilir)
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Yaz 'HATA: winget yok. Microsoft Store > App Installer guncellenmeli.'; return
}
foreach ($p in 'Git.Git', 'Python.Python.3.12', 'Gyan.FFmpeg', 'BlenderFoundation.Blender') {
    winget list --id $p -e --accept-source-agreements | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Kuruluyor: $p"
        winget install --id $p -e --source winget --silent --accept-package-agreements --accept-source-agreements
    }
    winget list --id $p -e --accept-source-agreements | Out-Null
    if ($LASTEXITCODE -eq 0) { Yaz "TAMAM: $p" } else { Yaz "HATA: $p kurulamadi" }
}
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')

# 2) Prizdeyken uyumasin, kapak kapaninca da calissin (pil ayarlari degismez)
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setactive SCHEME_CURRENT
if ($LASTEXITCODE -eq 0) { Yaz 'TAMAM: prizdeyken uyku kapali' } else { Yaz 'HATA: guc ayari yapilamadi' }

# 3) Ekran karti
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Yaz ("Ekran karti: " + (nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader))
} else { Yaz 'HATA: nvidia-smi yok, NVIDIA surucusu kurulmali' }

# 4) Proje kodu (herkese acik depo, anahtar icermez)
$Kod = Join-Path $Kok 'kod'
if (Test-Path (Join-Path $Kod '.git')) { git -C $Kod pull --ff-only }
else { git clone --depth 1 https://github.com/omerfarukiris/asirlarin-sesi-otomasyon.git $Kod }
if (Test-Path (Join-Path $Kod 'huzur.py')) { Yaz 'TAMAM: proje kodu' } else { Yaz 'HATA: proje kodu alinamadi' }

# 5) FLUX.1-schnell (Mac'tekiyle ayni model dosyalari) + CUDA'li stable-diffusion.cpp
$hf = 'https://huggingface.co/second-state/FLUX.1-schnell-GGUF/resolve/main'
$tamam = $true
if (-not (Indir "$hf/flux1-schnell-Q4_0.gguf" (Join-Path $Model 'flux1-schnell-q4_0.gguf'))) { $tamam = $false }
if (-not (Indir "$hf/t5xxl-Q4_0.gguf" (Join-Path $Model 't5xxl-q4_0.gguf'))) { $tamam = $false }
if (-not (Indir "$hf/ae.safetensors" (Join-Path $Model 'ae.safetensors'))) { $tamam = $false }
if (-not (Indir "$hf/clip_l.safetensors" (Join-Path $Model 'clip_l.safetensors'))) { $tamam = $false }
$Sd = Join-Path $Model 'sd'
if (-not (Test-Path (Join-Path $Sd 'tamam'))) {
    New-Item -ItemType Directory -Force -Path $Sd | Out-Null
    $surum = Invoke-RestMethod 'https://api.github.com/repos/leejet/stable-diffusion.cpp/releases/latest'
    $say = 0
    foreach ($a in $surum.assets) {
        if ($a.name -match 'win-cu(da)?12-x64\.zip$') {
            $zip = Join-Path $Model $a.name
            if (Indir $a.browser_download_url $zip) { Expand-Archive -Force -Path $zip -DestinationPath $Sd; $say++ }
        }
    }
    if ($say -ge 2) { New-Item -ItemType File -Force -Path (Join-Path $Sd 'tamam') | Out-Null }
    else { Yaz 'HATA: stable-diffusion.cpp eksik indi'; $tamam = $false }
}

# 6) Deneme resmi
$exe = Get-ChildItem -Path $Sd -Recurse -Include 'sd-cli.exe', 'sd.exe' | Select-Object -First 1
$resim = Join-Path $Kok 'deneme.png'
if ($tamam -and $exe) {
    Remove-Item $resim -ErrorAction SilentlyContinue
    $t = Get-Date
    & $exe.FullName --diffusion-model (Join-Path $Model 'flux1-schnell-q4_0.gguf') --vae (Join-Path $Model 'ae.safetensors') `
        --clip_l (Join-Path $Model 'clip_l.safetensors') --t5xxl (Join-Path $Model 't5xxl-q4_0.gguf') `
        -p 'Flat illustration, warm amber sunset, a medieval caravan crossing a mountain pass, seen from behind' `
        --cfg-scale 1.0 --sampling-method euler --steps 4 -W 768 -H 1344 --vae-tiling -o $resim
    $sn = [math]::Round(((Get-Date) - $t).TotalSeconds)
    if (Test-Path $resim) { Yaz "TAMAM: deneme resmi $sn sn" } else { Yaz "HATA: deneme resmi cikmadi ($sn sn)" }
} else { Yaz 'ATLANDI: deneme resmi' }

# 7) Blender ekran kartini goruyor mu
$bl = Get-ChildItem -Path "$env:ProgramFiles\Blender Foundation" -Recurse -Filter 'blender.exe' -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if ($bl) {
    $py = Join-Path $Kok 'kart.py'
    Set-Content -Path $py -Encoding ASCII -Value @(
        'import bpy',
        'p = bpy.context.preferences.addons["cycles"].preferences',
        'print("KART", bpy.app.version_string, [d.name for d in p.get_devices_for_type("OPTIX")])')
    $cikti = & $bl.FullName -b --factory-startup -P $py | Select-String '^KART'
    if ($cikti) { Yaz "Blender: $cikti" } else { Yaz 'HATA: Blender acildi ama kart okunamadi' }
} else { Yaz 'HATA: blender.exe bulunamadi' }

Write-Host ''
Write-Host '===== BITTI. Asagidaki raporu Claude sohbetine yapistir ====='
Get-Content $Rapor
if (Test-Path $resim) { Invoke-Item $resim }
