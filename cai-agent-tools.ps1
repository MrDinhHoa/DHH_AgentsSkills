# ==============================================================
# Cai dat bo cong cu AI & moi truong dev cho may moi (khong can Admin)
# Gom: Python 3.14, Node.js LTS, Codex CLI, Claude Code CLI, Gemini CLI, agy
# Cach dung: nhap dup cai-agent-tools.bat hoac chay .\cai-agent-tools.ps1
# ==============================================================

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Add-UserPath([string]$Dir) {
    if (-not (Test-Path $Dir)) { return }
    $current = [Environment]::GetEnvironmentVariable('Path', 'User')
    $parts = ($current -split ';') | Where-Object { $_ }
    if ($parts -notcontains $Dir) {
        $newPath = if ($current) { "$Dir;$current" } else { $Dir }
        [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
        Write-Host "[PATH] Da them: $Dir" -ForegroundColor Green
    }
    if (($env:Path -split ';') -notcontains $Dir) {
        $env:Path = "$Dir;$env:Path"
    }
}

Write-Host "=== 1. Kiem tra Python 3.14 ===" -ForegroundColor Cyan
$py314 = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python314\python.exe'
if (Test-Path $py314) {
    Write-Host "[OK] Da co Python 3.14: $(& $py314 --version)" -ForegroundColor Green
} else {
    Write-Host "[..] Dang tai va cai Python 3.14.11 (64-bit)..." -ForegroundColor Yellow
    $pyInstaller = Join-Path $env:TEMP 'python-3.14.11-amd64.exe'
    Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe' -OutFile $pyInstaller -UseBasicParsing
    $p = Start-Process -FilePath $pyInstaller -ArgumentList '/quiet InstallAllUsers=0 PrependPath=1 Include_test=0' -Wait -PassThru
    Remove-Item $pyInstaller -Force -ErrorAction SilentlyContinue
    if ($p.ExitCode -ne 0) { throw "Cai Python that bai (exit $($p.ExitCode))" }
    Write-Host "[OK] Da cai Python 3.14.11" -ForegroundColor Green
}
Add-UserPath (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python314')
Add-UserPath (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python314\Scripts')

Write-Host "`n=== 2. Kiem tra Node.js ===" -ForegroundColor Cyan
$nodeLocal = Join-Path $env:LOCALAPPDATA 'Programs\nodejs'
Add-UserPath $nodeLocal
if (Get-Command node -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Da co Node.js: $(node --version)" -ForegroundColor Green
} else {
    Write-Host "[..] Dang tai Node.js LTS portable (64-bit)..." -ForegroundColor Yellow
    $index = (Invoke-WebRequest -Uri 'https://nodejs.org/dist/index.json' -UseBasicParsing).Content | ConvertFrom-Json
    $lts = $index | Where-Object { $_.lts } | Select-Object -First 1
    $ver = $lts.version
    $zipUrl = "https://nodejs.org/dist/$ver/node-$ver-win-x64.zip"
    $zipFile = Join-Path $env:TEMP "node-$ver-win-x64.zip"
    $extractDir = Join-Path $env:TEMP "node-$ver-extract"
    Invoke-WebRequest -Uri $zipUrl -OutFile $zipFile -UseBasicParsing
    if (Test-Path $extractDir) { Remove-Item $extractDir -Recurse -Force }
    Expand-Archive -Path $zipFile -DestinationPath $extractDir -Force
    New-Item -ItemType Directory -Force -Path $nodeLocal | Out-Null
    Copy-Item -Path (Join-Path $extractDir "node-$ver-win-x64\*") -Destination $nodeLocal -Recurse -Force
    Remove-Item $zipFile, $extractDir -Recurse -Force -ErrorAction SilentlyContinue
    Add-UserPath $nodeLocal
    Write-Host "[OK] Da cai Node.js $ver vao $nodeLocal" -ForegroundColor Green
}

$npmBin = Join-Path $env:APPDATA 'npm'
New-Item -ItemType Directory -Force -Path $npmBin | Out-Null
Add-UserPath $npmBin

Write-Host "`n=== 3. Cai Codex, Claude Code, Gemini CLI ===" -ForegroundColor Cyan
$npmPkgs = @(
    @{ Cmd = 'codex';  Pkg = '@openai/codex' },
    @{ Cmd = 'claude'; Pkg = '@anthropic-ai/claude-code' },
    @{ Cmd = 'gemini'; Pkg = '@google/gemini-cli' }
)
foreach ($item in $npmPkgs) {
    if (Get-Command $item.Cmd -ErrorAction SilentlyContinue) {
        Write-Host "[OK] Da co $($item.Cmd): $(& $item.Cmd --version)" -ForegroundColor Green
    } else {
        Write-Host "[..] Dang cai $($item.Pkg)..." -ForegroundColor Yellow
        npm install -g $item.Pkg
    }
}

Write-Host "`n=== 4. Kiem tra Antigravity CLI (agy) ===" -ForegroundColor Cyan
$agyBin = Join-Path $env:LOCALAPPDATA 'agy\bin'
Add-UserPath $agyBin
if (Get-Command agy -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Da co agy: $(agy --version)" -ForegroundColor Green
} else {
    Write-Host "[..] Dang cai agy..." -ForegroundColor Yellow
    $agyScript = Join-Path $env:TEMP 'agy_install.ps1'
    Invoke-WebRequest -Uri 'https://antigravity.google/cli/install.ps1' -OutFile $agyScript -UseBasicParsing
    & $agyScript
    Remove-Item $agyScript -Force -ErrorAction SilentlyContinue
    Add-UserPath $agyBin
    Write-Host "[OK] Da cai agy: $(agy --version)" -ForegroundColor Green
}

Write-Host "`n>>> HOAN TAT CAI DAT CONG CU <<<" -ForegroundColor Green
Write-Host "Mo Terminal moi de nhan PATH. Lan dau dung: chay 'codex login', 'claude', 'agy' de dang nhap." -ForegroundColor Yellow
