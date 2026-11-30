#requires -Version 5.1
[CmdletBinding()]
param([string]$Path = '')
$ErrorActionPreference = 'Stop'
if (-not $Path) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialog.Description = '选择包含 _original 备份的照片目录'
    try { if ($dialog.ShowDialog() -eq 'OK') { $Path = $dialog.SelectedPath } }
    finally { $dialog.Dispose() }
}
if (-not $Path) { return }
$preview = & (Join-Path $PSScriptRoot 'organize-backups.ps1') -Path $Path -DryRun -PassThru
if ($preview.Planned -and (Read-Host '输入 Y 集中收纳备份，回车取消') -match '^(y|yes|是)$') {
    & (Join-Path $PSScriptRoot 'organize-backups.ps1') -Path $Path
}
$null = Read-Host '按回车关闭'
