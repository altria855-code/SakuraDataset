param(
  [string]$InstallDir = "$env:LOCALAPPDATA\Programs\SakuraDataset",
  [string]$Source = $PSScriptRoot,
  [switch]$NoShortcuts
)

$ErrorActionPreference = "Stop"
$Source = (Resolve-Path $Source).Path
$InstallDir = [System.IO.Path]::GetFullPath($InstallDir)

if ((Resolve-Path $Source).Path -eq $InstallDir) {
  throw "安装目录不能是源目录本身：$InstallDir"
}
if (-not (Test-Path (Join-Path $Source "SakuraDataset.exe"))) {
  throw "源目录缺少 SakuraDataset.exe：$Source"
}

Write-Host "正在安装 Sakura Dataset..."
Write-Host "  源目录: $Source"
Write-Host "  安装到: $InstallDir"
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null

# /E 包含空目录；排除测试/源码缓存，保留 runtime 和前端 dist
$robocopyArgs = @($Source, $InstallDir, "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NC", "/NS",
  "/XD", "__pycache__", ".pytest_cache", "tests", ".venv", "/XF", "*.pyc")
$result = Start-Process -FilePath "robocopy.exe" -ArgumentList $robocopyArgs -Wait -PassThru -NoNewWindow
if ($result.ExitCode -ge 8) {
  throw "复制失败，robocopy 退出码：$($result.ExitCode)"
}

if (-not $NoShortcuts) {
  $shell = New-Object -ComObject WScript.Shell
  $target = Join-Path $InstallDir "SakuraDataset.exe"
  $desktop = [Environment]::GetFolderPath("Desktop")
  $startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
  foreach ($folder in @($desktop, $startMenu)) {
    $link = $shell.CreateShortcut((Join-Path $folder "Sakura Dataset.lnk"))
    $link.TargetPath = $target
    $link.WorkingDirectory = $InstallDir
    $link.Description = "Sakura Dataset"
    $link.Save()
  }
  $uninstall = $shell.CreateShortcut((Join-Path $startMenu "卸载 Sakura Dataset.lnk"))
  $uninstall.TargetPath = "powershell.exe"
  $uninstall.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$InstallDir\uninstall.ps1`""
  $uninstall.WorkingDirectory = $InstallDir
  $uninstall.Save()
}

$shortcutNote = if ($NoShortcuts) { "（测试模式，未创建快捷方式）" } else { "桌面和开始菜单快捷方式已创建" }
Write-Host "安装完成。$shortcutNote"
Write-Host "项目数据不会删除；默认位置：$env:LOCALAPPDATA\SakuraDataset"
