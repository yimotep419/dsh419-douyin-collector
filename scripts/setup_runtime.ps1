#requires -Version 5.1
<#
.SYNOPSIS
    创建 DSH419 抖音采集工具的运行时环境（venv）、安装依赖并打引擎补丁。
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\setup_runtime.ps1
#>
param(
    [string]$RuntimeDir = (Join-Path $PSScriptRoot "..\.venv")
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repo

if (-not (Test-Path $RuntimeDir)) {
    Write-Host "[1/4] 创建虚拟环境: $RuntimeDir"
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.11 -m venv $RuntimeDir
    } else {
        & python -m venv $RuntimeDir
    }
    if ($LASTEXITCODE -ne 0) { throw "创建虚拟环境失败（需要 Python 3.11）" }
} else {
    Write-Host "[1/4] 复用已有虚拟环境: $RuntimeDir"
}

$py = Join-Path $RuntimeDir "Scripts\python.exe"
if (-not (Test-Path $py)) { throw "找不到 $py" }

Write-Host "[2/4] 安装依赖"
& $py -m pip install --disable-pip-version-check -q --upgrade pip
& $py -m pip install --disable-pip-version-check -q -r (Join-Path $repo "requirements-dev.txt")
if ($LASTEXITCODE -ne 0) { throw "pip 安装依赖失败" }

Write-Host "[3/4] 给下载引擎打补丁（合集日期过滤 / 浏览器兜底用系统 Edge）"
& $py (Join-Path $repo "src\patch_engine.py") $RuntimeDir
if ($LASTEXITCODE -ne 0) { throw "patch_engine 失败" }

Write-Host "[4/4] 运行链接解析自测"
& $py (Join-Path $repo "tests\test_links.py")
if ($LASTEXITCODE -ne 0) { throw "test_links 未通过" }

Write-Host ""
Write-Host "完成。启动 GUI："
Write-Host "  $py $(Join-Path $repo 'src\gui.py')"
