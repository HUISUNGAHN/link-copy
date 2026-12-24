# 링크 공유 PC 버전 EXE 빌드 (Windows 10/11, PowerShell 5.1 이상)
#  1) Python 3.12 확인(없으면 winget으로 설치)  2) 빌드용 가상환경·패키지
#  3) yt-dlp(nightly)·FFmpeg·Deno 받기  4) 단위 테스트  5) PyInstaller로 EXE  6) 압축 파일·바탕화면 바로가기
# 옵션: -NoOpen -Python <경로> (자동 빌드)  -OneFile (EXE 하나로, 실행이 조금 느림)  -RefreshBin (yt-dlp·FFmpeg·Deno 다시 받기)  -NoShortcut
param(
    [switch]$OneFile,
    [switch]$RefreshBin,
    [switch]$NoShortcut,
    [switch]$NoOpen,        # 끝나고 폴더를 열지 않음 (자동 빌드용)
    [string]$Python = ''    # 쓸 python.exe 경로 (자동 빌드용)
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$Root = Split-Path -Parent $PSScriptRoot          # desktop 폴더
$Bin = Join-Path $Root 'bin'
$Dist = Join-Path $Root 'dist'
$Work = Join-Path $Root 'build\pyi'
$Venv = Join-Path $Root '.venv-build'
$Log = Join-Path $Root 'build\build-exe.log'
New-Item -ItemType Directory -Force -Path $Bin, $Dist, $Work | Out-Null
try { Start-Transcript -Path $Log -Force | Out-Null } catch {}

function Step($text) { Write-Host ''; Write-Host "==> $text" -ForegroundColor Cyan }
function Fail($text) {
    Write-Host ''
    Write-Host "실패: $text" -ForegroundColor Red
    Write-Host "기록: $Log"
    try { Stop-Transcript | Out-Null } catch {}
    exit 1
}

function Find-Python {
    foreach ($v in '3.12', '3.13') {
        $p = & py "-$v" -c "import sys;print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $p) { return $p.Trim() }
    }
    foreach ($d in "$env:LOCALAPPDATA\Programs\Python\Python312", "$env:LOCALAPPDATA\Programs\Python\Python313",
                   "$env:ProgramFiles\Python312", "$env:ProgramFiles\Python313") {
        $exe = Join-Path $d 'python.exe'
        if (Test-Path $exe) { return $exe }
    }
    return $null
}

function Download($url, $out) {
    for ($i = 1; $i -le 3; $i++) {
        try {
            Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing -UserAgent 'LinkShare-build'
            if ((Test-Path $out) -and (Get-Item $out).Length -gt 0) { return $true }
        } catch {
            Write-Host "  다시 시도($i/3): $($_.Exception.Message)" -ForegroundColor Yellow
            Start-Sleep -Seconds (3 * $i)
        }
    }
    return $false
}

function Get-FromZip($url, $names) {
    $tmp = Join-Path $env:TEMP ("ytshare-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    $zip = Join-Path $tmp 'a.zip'
    if (-not (Download $url $zip)) { return $false }
    Expand-Archive -Path $zip -DestinationPath (Join-Path $tmp 'x') -Force
    foreach ($n in $names) {
        $f = Get-ChildItem -Path (Join-Path $tmp 'x') -Recurse -Filter $n | Select-Object -First 1
        if (-not $f) { return $false }
        Copy-Item $f.FullName (Join-Path $Bin $n) -Force
    }
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    return $true
}

# ---- 1. Python ----
Step 'Python 확인'
$Py = if ($Python) { $Python } else { Find-Python }
if (-not $Py) {
    Write-Host '  Python 3.12이 없어 설치합니다 (winget)'
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
    $Py = Find-Python
}
if (-not $Py) { Fail 'Python 3.12을 찾거나 설치하지 못했어요. https://www.python.org 에서 3.12을 설치한 뒤 다시 실행해 주세요' }
Write-Host "  $Py"

# ---- 2. 가상환경·패키지 ----
Step '빌드용 패키지 설치 (처음엔 몇 분 걸려요)'
$VPy = Join-Path $Venv 'Scripts\python.exe'
if (-not (Test-Path $VPy)) {
    & $Py -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Fail '가상환경을 만들지 못했어요' }
}
& $VPy -m pip install --disable-pip-version-check -q --upgrade pip
& $VPy -m pip install --disable-pip-version-check -q -r (Join-Path $Root 'requirements-build.txt')
if ($LASTEXITCODE -ne 0) { Fail '패키지를 설치하지 못했어요 (인터넷 연결 확인)' }

# ---- 3. yt-dlp·FFmpeg·Deno ----
Step '다운로드 엔진 받기 (yt-dlp nightly, FFmpeg, Deno)'
$ytdlp = Join-Path $Bin 'yt-dlp.exe'
if ($RefreshBin -or -not (Test-Path $ytdlp)) {
    Write-Host '  yt-dlp (nightly)'
    if (-not (Download 'https://github.com/yt-dlp/yt-dlp-nightly-builds/releases/latest/download/yt-dlp.exe' $ytdlp)) {
        Fail 'yt-dlp를 받지 못했어요'
    }
}
if ($RefreshBin -or -not (Test-Path (Join-Path $Bin 'ffmpeg.exe'))) {
    Write-Host '  FFmpeg (약 100MB)'
    if (-not (Get-FromZip 'https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip' @('ffmpeg.exe', 'ffprobe.exe'))) {
        Fail 'FFmpeg를 받지 못했어요'
    }
}
if ($RefreshBin -or -not (Test-Path (Join-Path $Bin 'deno.exe'))) {
    Write-Host '  Deno (YouTube JS 처리용)'
    if (-not (Get-FromZip 'https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip' @('deno.exe'))) {
        Fail 'Deno를 받지 못했어요'
    }
}
Write-Host ('  yt-dlp ' + (& $ytdlp --version))

# ---- 4. 아이콘·테스트 ----
Step '아이콘 만들기, 단위 테스트'
Push-Location $Root
& $VPy (Join-Path $Root 'build\make_icon.py')
if ($LASTEXITCODE -ne 0) { Pop-Location; Fail '아이콘을 만들지 못했어요' }
$env:QT_QPA_PLATFORM = 'offscreen'
& $VPy -m pytest -q tests
$testCode = $LASTEXITCODE
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
Pop-Location
if ($testCode -ne 0) { Fail '단위 테스트가 실패했어요' }

# ---- 5. EXE ----
Step 'EXE 만들기 (PyInstaller)'
$version = (Select-String -Path (Join-Path $Root 'linkshare\__init__.py') -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
$pyiArgs = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed', '--name', 'LinkShare',
          '--icon', (Join-Path $Root 'assets\icon.ico'),
          '--add-data', ((Join-Path $Root 'bin') + ';bin'),
          '--add-data', ((Join-Path $Root 'assets') + ';assets'),
          '--distpath', $Dist, '--workpath', $Work, '--specpath', $Work,
          '--exclude-module', 'tkinter', '--exclude-module', 'pytest')
if ($OneFile) { $pyiArgs += '--onefile' }
$pyiArgs += (Join-Path $Root 'run.py')
Push-Location $Root
& $VPy @pyiArgs
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0) { Fail 'EXE를 만들지 못했어요' }

if ($OneFile) {
    $Exe = Join-Path $Dist 'LinkShare.exe'
    $Zip = Join-Path $Dist "LinkShare-$version.zip"
    Compress-Archive -Path $Exe -DestinationPath $Zip -Force
} else {
    $Exe = Join-Path $Dist 'LinkShare\LinkShare.exe'
    $Zip = Join-Path $Dist "LinkShare-$version.zip"
    if (Test-Path $Zip) { Remove-Item $Zip -Force }
    Compress-Archive -Path (Join-Path $Dist 'LinkShare') -DestinationPath $Zip -Force
}
if (-not (Test-Path $Exe)) { Fail 'EXE 파일이 없어요' }

# ---- 6. 바로가기 ----
if (-not $NoShortcut) {
    try {
        $sh = New-Object -ComObject WScript.Shell
        $lnk = $sh.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) '링크 공유.lnk'))
        $lnk.TargetPath = $Exe
        $lnk.WorkingDirectory = Split-Path $Exe
        $lnk.IconLocation = "$Exe,0"
        $lnk.Save()
        Write-Host '  바탕화면에 "링크 공유" 바로가기를 만들었어요'
    } catch { Write-Host '  바로가기는 만들지 못했어요 (건너뜀)' -ForegroundColor Yellow }
}

Write-Host ''
Write-Host '완료!' -ForegroundColor Green
Write-Host "  실행 파일: $Exe"
Write-Host "  압축 파일: $Zip  (다른 PC에 옮길 때)"
Write-Host '  처음 실행할 때 "Windows의 PC 보호" 창이 뜨면: 추가 정보 → 실행'
try { Stop-Transcript | Out-Null } catch {}
if (-not $NoOpen) { Start-Process explorer.exe (Split-Path $Exe) }
exit 0
