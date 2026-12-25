#requires -Version 5.1
<#
.SYNOPSIS
    组装可直接分发的 Release 目录（exe + runtime + 启动脚本 + 文档）。
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\package_release.ps1
#>
param(
    [string]$RuntimeDir = (Join-Path $PSScriptRoot "..\.venv"),
    [string]$OutDir = (Join-Path $PSScriptRoot "..\release\DSH419抖音采集工具2026")
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repo
$Name = "DSH419抖音采集工具2026"
$exe = Join-Path $repo "dist\$Name.exe"
if (-not (Test-Path $exe)) {
    Write-Host "未找到 dist\$Name.exe，先执行构建…"
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_exe.ps1") -RuntimeDir $RuntimeDir -Name $Name
}

Write-Host "[1/3] 准备目录: $OutDir"
if (Test-Path $OutDir) { Remove-Item -Recurse -Force $OutDir }
New-Item -ItemType Directory -Force -Path $OutDir, (Join-Path $OutDir "config"), (Join-Path $OutDir "tmp") | Out-Null

Write-Host "[2/3] 复制程序、脚本与文档"
Copy-Item $exe (Join-Path $OutDir "$Name.exe")
foreach ($f in "run_engine.py", "douyin_links.py", "login_helper.py", "patch_engine.py") {
    Copy-Item (Join-Path $repo "src\$f") (Join-Path $OutDir $f)
}
Copy-Item (Join-Path $repo "tests\test_links.py") (Join-Path $OutDir "test_links.py")
Copy-Item (Join-Path $repo "src\dsh419.ico") $OutDir
Copy-Item (Join-Path $repo "assets\dsh419_logo.png") $OutDir
Copy-Item (Join-Path $repo "docs\使用说明.md") $OutDir
Copy-Item (Join-Path $repo "docs\逆向分析报告.md") $OutDir
Copy-Item (Join-Path $repo "LICENSE") $OutDir
Copy-Item (Join-Path $repo "NOTICE") $OutDir

Write-Host "[3/3] 复制运行时（robocopy）"
robocopy $RuntimeDir (Join-Path $OutDir "runtime") /E /XD __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy 复制运行时失败 (exit=$LASTEXITCODE)" }

Write-Host ""
Write-Host "完成: $OutDir"
Write-Host "提示: runtime 依赖本机 Python 3.11（pyvenv.cfg 的 home 路径）。给其他机器分发时，"
Write-Host "      可在目标机器先执行 scripts\setup_runtime.ps1 后重新 package_release。"
