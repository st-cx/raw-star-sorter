#requires -Version 5.1
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Path,[Parameter(Mandatory)][string]$Engine,
      [ValidateSet('Move','Sort','Resume','Restore','Undo')][string]$Action,[string]$Plan)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Threading.Thread]::CurrentThread.CurrentUICulture = 'zh-CN'
. (Join-Path $Engine 'workflow-common.ps1')
. (Join-Path $Engine 'merge-transfer.ps1')
$root = (Get-Item -LiteralPath $Path).FullName
$StudioTransfer = $true
$photoFolders = @('0','1','2','3','4','5','matched_nef','matched_jpg','unmatched_nef')
$pendingFile = Assert-LocalPath $root (Join-Path $root '.raw-star-sorter\studio-merge-pending.json')
function Test-StudioItem($Source,$Relative,$Extensions) {
    $sub = [IO.Path]::GetDirectoryName($Relative)
    $parts = $Source.Substring($root.TrimEnd('\').Length + 1) -split '[\\/]'
    if ($parts | Where-Object { $_.StartsWith('.') }) { return $false }
    if ($sub -and ($sub.StartsWith('.') -or $sub.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0)) { return $false }
    return -not [IO.Path]::IsPathRooted($Relative) -and [IO.Path]::GetFileName($Source) -ceq [IO.Path]::GetFileName($Relative) -and [IO.Path]::GetExtension($Source) -in $Extensions
}
if ($Action -eq 'Undo') {
    & (Join-Path $Engine 'undo-last-sort.ps1') -Path $root
    return
}
$lock = Open-WorkflowLock $root
try {
    if ($Action -in 'Resume','Restore') {
        $journal = Read-MergeJournal $pendingFile
        if ($Action -eq 'Resume') {
            Complete-MergeMove $journal
            [IO.File]::WriteAllText((Join-Path $journal.Destination '.raw-star-export'),'RawStarStudio')
        } else { Restore-UnpublishedMerge $journal }
        return
    }
    if ([IO.File]::Exists($pendingFile)) { throw '此批次上次移动中断。请先从工作台的工具菜单继续或撤回。' }
    $job = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($Plan))
    if ($job.Root -ne $root -or -not $job.Items.Count) { throw '计划与批次不符或为空。' }
    $seen = @{}
    foreach ($item in $job.Items) {
        $source = Assert-LocalPath $root $item.From
        if (-not (Test-StudioItem $source $item.Relative $job.Extensions) -or $seen.ContainsKey($item.Relative)) { throw "无效或冲突的移动路径：$source" }
        $seen[$item.Relative] = $true
        Assert-MergeStamp $source $item
        if ($Action -eq 'Sort') {
            if ([IO.Path]::GetDirectoryName($item.Relative) -notin '0','1','2','3','4','5') { throw '无效的星级目录。' }
            $target = Assert-LocalPath $root (Join-Path $root $item.Relative)
            if (Test-Path -LiteralPath $target) { throw "目标已存在：$target" }
        }
    }
    if ($Action -eq 'Move') {
        $out = Resolve-MergeDestination $job.Destination
        if (Test-Path -LiteralPath $out) { throw "交付目录已存在：$out" }
        $journal = [pscustomobject]@{ Version=2; Id=[Guid]::NewGuid().ToString('N'); Root=$root; Destination=$out; Items=$job.Items; Extensions=$job.Extensions }
        $null = Get-MergeTransaction $journal
        Save-MergeJournal $journal $pendingFile
        Complete-MergeMove $journal
        [IO.File]::WriteAllText((Join-Path $out '.raw-star-export'),'RawStarStudio')
        return
    }
    $history = New-MoveHistory $root
    try {
        $index = 0
        foreach ($group in ($job.Items | Group-Object Group)) {
            $completed = @()
            foreach ($item in $group.Group) {
                $target = Assert-LocalPath $root (Join-Path $root $item.Relative)
                $index++
                Write-HistoryEvent $history.Writer @{Type='Move'; Id=$index; From=$item.From; To=$target; Length=$item.Length; ModifiedTicks=$item.Ticks} -Buffered
                $item | Add-Member -NotePropertyName HistoryId -NotePropertyValue $index
            }
            Flush-HistoryEvents $history.Writer
            try {
                foreach ($item in $group.Group) {
                    $target = Assert-LocalPath $root (Join-Path $root $item.Relative)
                    $null = Assert-LocalPath $root $item.From
                    Assert-MergeStamp $item.From $item
                    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
                    [IO.File]::Move($item.From,$target)
                    $completed += $item
                    Write-HistoryEvent $history.Writer @{Type='Moved';Id=$item.HistoryId} -Buffered
                }
            } catch {
                foreach ($item in $completed) { [IO.File]::Move((Join-Path $root $item.Relative),$item.From) }
                throw
            }
        }
        Write-HistoryEvent $history.Writer @{Type='Finished'; Files=$index}
    } finally { $history.Writer.Dispose() }
} finally { $lock.Dispose() }
