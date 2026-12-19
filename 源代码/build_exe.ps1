# 重新打包单文件 EXE：右键“使用 PowerShell 运行”，或执行：
#   pwsh -File .\build_exe.ps1
# 可用参数：-Python "C:\Path\To\python.exe"
param(
    [string]$Python = "C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe"
)

$ErrorActionPreference = "Stop"
$src = $PSScriptRoot
$proj = Split-Path -Parent $src
$build = Join-Path $src "build"
$dist = Join-Path $build "dist"
$spec = Join-Path $build "spec"
$exeName = "C版_报销单排版助手"

if (-not (Test-Path -LiteralPath $Python)) {
    $Python = (Get-Command python -ErrorAction Stop).Source
}

Write-Host "使用 Python：$Python"
& $Python -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name $exeName `
    --icon (Join-Path $src "assets\app.ico") `
    --add-data "$(Join-Path $src 'assets');assets" `
    --paths $src `
    --distpath $dist `
    --workpath (Join-Path $build "work") `
    --specpath $spec `
    (Join-Path $src "main.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败，退出码 $LASTEXITCODE" }

$built = Join-Path $dist "$exeName.exe"
if (-not (Test-Path -LiteralPath $built)) { throw "未找到打包产物：$built" }
$target = Join-Path $proj "$exeName.exe"
Copy-Item -LiteralPath $built -Destination $target -Force
$sizeMb = [math]::Round((Get-Item -LiteralPath $target).Length / 1MB, 1)
Write-Host "打包完成：$target（$sizeMb MB）"