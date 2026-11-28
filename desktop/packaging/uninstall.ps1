param([switch]$Yes)

$InstallDir = $PSScriptRoot
if (-not $Yes) {
  $answer = Read-Host "卸载 Sakura Dataset 程序？项目数据不会被删除。输入 YES 确认"
  if ($answer -ne "YES") {
    Write-Host "已取消"
    exit 0
  }
}

$desktop = [Environment]::GetFolderPath("Desktop")
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$paths = New-Object System.Collections.ArrayList
[void]$paths.Add((Join-Path $desktop "Sakura Dataset.lnk"))
[void]$paths.Add((Join-Path $startMenu "Sakura Dataset.lnk"))
[void]$paths.Add((Join-Path $startMenu "卸载 Sakura Dataset.lnk"))

foreach ($path in $paths) {
  if (Test-Path $path) { Remove-Item $path -Force }
}

Write-Host "正在删除程序目录：$InstallDir"
Start-Sleep -Milliseconds 300
Remove-Item $InstallDir -Recurse -Force
Write-Host "卸载完成。项目数据仍保留在 $env:LOCALAPPDATA\SakuraDataset"
