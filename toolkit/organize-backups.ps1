#requires -Version 5.1
<#
.SYNOPSIS
    将照片旁的 ExifTool _original 备份集中归档，不删除备份或修改照片。
.DESCRIPTION
    递归扫描指定目录，排除工具和记录目录，跳过链接与缺少现用文件的备份。
    先预览；执行生成独立归档目录和路径清单。同名文件从不覆盖。
#>
[CmdletBinding()]
param([string]$Path = '.', [string]$ScanPath = '', [switch]$DryRun, [switch]$PassThru)
$ErrorActionPreference = 'Stop'
if (-not $PSBoundParameters.ContainsKey('Path')) { $Path = $PSScriptRoot }
. (Join-Path $PSScriptRoot 'metadata-backup.ps1')
$rootItem = Get-Item -LiteralPath $Path -Force
if (-not $rootItem.PSIsContainer -or $rootItem.PSProvider.Name -ne 'FileSystem') { throw '请选择照片文件夹。' }
$root = $rootItem.FullName
$null = Assert-LocalPath $root $root
if ($ScanPath -and -not [IO.Path]::IsPathRooted($ScanPath)) { $ScanPath = Join-Path $root $ScanPath }
$lock = $null
$moved = [Collections.Generic.List[object]]::new()
$archive = ''
$manifest = ''
try {
    if (-not $DryRun) { $lock = Open-WorkflowLock $root }
    $plan = Get-OriginalBackupPlan $root $ScanPath
    $bytes = 0L
    foreach ($file in $plan.Files) { $bytes += $file.Bytes }
    Write-Host ("可整理备份：{0} 个，共 {1:N2} GB；另有 {2} 项保留或跳过。" -f $plan.Files.Count, ($bytes / 1GB), $plan.Skipped.Count) -ForegroundColor Cyan
    foreach ($message in $plan.Skipped) { Write-Warning $message }
    if ($DryRun) {
        Write-Host '预览：备份将移入 .raw-star-sorter\metadata-backups，保留原目录结构；照片和备份内容均不修改。'
        $index = 0
        foreach ($file in $plan.Files) {
            if ($index++ -lt 20) { Write-Host ('  ' + $file.Relative) } else { Write-Verbose $file.Source }
        }
    }
    elseif ($plan.Files.Count) {
        $name = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [Guid]::NewGuid().ToString('N')
        $archive = Get-MetadataBackupRoot $root
        $runDirectory = Assert-LocalPath $root (Join-Path $archive ('imported\' + $name))
        $rows = foreach ($file in $plan.Files) {
            # Reuse these first backups on later syncs instead of copying every RAW again.
            $destination = Assert-LocalPath $root (Join-Path $archive ('first\' + $file.Relative))
            if (Test-Path -LiteralPath $destination) {
                $destination = Assert-LocalPath $root (Join-Path $runDirectory $file.Relative)
            }
            if (Test-Path -LiteralPath $destination) { throw "归档目标已存在：$destination" }
            [pscustomobject]@{ Source = $file.Source; Destination = $destination; Current = $file.Current; Bytes = $file.Bytes; Status = 'Planned' }
        }
        [IO.Directory]::CreateDirectory($runDirectory) | Out-Null
        $manifest = Join-Path $runDirectory '归档清单.csv'
        Export-PlanCsv $rows $manifest
        try {
            foreach ($row in $rows) {
                $null = Assert-LocalPath $root $row.Source
                $null = Assert-LocalPath $root $row.Destination
                $null = Assert-LocalPath $root $row.Current
                if (-not [IO.File]::Exists($row.Current)) { throw "现用文件已被移动，请重新预览：$($row.Current)" }
                [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($row.Destination)) | Out-Null
                [IO.File]::Move($row.Source, $row.Destination)
                $moved.Add($row)
                $row.Status = 'Archived'
            }
        }
        catch {
            # On ordinary errors, reverse completed moves. The manifest also maps interrupted runs.
            for ($index = $moved.Count - 1; $index -ge 0; $index--) {
                $row = $moved[$index]
                try { [IO.File]::Move($row.Destination, $row.Source); $row.Status = 'RolledBack' }
                catch { $row.Status = 'RollbackFailed'; Write-Warning "备份仍在归档目录，请查看清单：$($row.Destination)" }
            }
            throw
        }
        finally { $rows | Export-Csv -LiteralPath $manifest -NoTypeInformation -Encoding UTF8 }
        Write-Host "已集中保存 $($moved.Count) 个备份：$archive" -ForegroundColor Green
        Write-Host '在 Bridge 中刷新原照片文件夹即可。归档不释放磁盘空间；备份仍可手动取回。'
    }
    else { Write-Host '没有需要整理的备份。' }
    if ($PassThru) {
        [pscustomobject]@{ Planned = $plan.Files.Count; Archived = $moved.Count; Skipped = $plan.Skipped.Count; Bytes = $bytes; ArchivePath = $archive; Manifest = $manifest; DryRun = [bool]$DryRun }
    }
}
finally { if ($lock) { $lock.Dispose() } }
