#requires -Version 5.1
<#
.SYNOPSIS
    使用 PyInstaller 构建 DSH419抖音采集工具2026.exe
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
#>
param(
    [string]$RuntimeDir = (Join-Path $PSScriptRoot "..\.venv"),
    [string]$Name = "DSH419抖音采集工具2026"
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repo

$py = Join-Path $RuntimeDir "Scripts\python.exe"
if (-not (Test-Path $py)) { throw "找不到运行时 $py，请先执行 scripts\setup_runtime.ps1" }

Write-Host "[1/2] 确认 PyInstaller"
& $py -m pip install --disable-pip-version-check -q "pyinstaller>=6.0"
if ($LASTEXITCODE -ne 0) { throw "安装 PyInstaller 失败" }

Write-Host "[2/2] 构建 $Name.exe"
& $py -m PyInstaller `
    --noconfirm --clean --onefile --noconsole `
    --name $Name `
    --icon (Join-Path $repo "src\dsh419.ico") `
    --add-data "$(Join-Path $repo 'src\dsh419.ico');." `
    --version-file (Join-Path $repo "version_info.txt") `
    --distpath (Join-Path $repo "dist") `
    --workpath (Join-Path $repo "build") `
    --specpath (Join-Path $repo "build") `
    (Join-Path $repo "src\gui.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }

Write-Host ""
Write-Host "构建完成: $(Join-Path $repo "dist\$Name.exe")"
