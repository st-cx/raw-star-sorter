#requires -Version 5.1
<#
.SYNOPSIS
    按 JPG 或未配对 RAW 已保存的星级，将 RAW 和已有 XMP 移入 0-5 文件夹。
.DESCRIPTION
    JPG/JPEG 留在原处。优先读取 Adobe XMP Rating，兼容 EXIF Rating；
    未配对 RAW 优先读取同名 XMP，其次读取 RAW 内嵌评分。主菜单与未配对 RAW 默认跳过未评分。拒绝标记 (-1) 跳过。
    -Review 在同一次调用内先预览再确认。再次运行可按新星级重新归类 RAW/XMP。
    -Interactive 在同一份预览中选择移动、同步配对标签或导出清单。
    全部读取和冲突检查通过后才移动文件，每张照片失败时撤回当前组。
    -Review 先展示计划并等待确认；若照片目录有变化，须重新预览。-DryRun 始终只预览。
.EXAMPLE
    .\sort-by-rating.ps1 -Path 'D:\照片' -DryRun
.EXAMPLE
    .\sort-by-rating.ps1 -Path 'D:\照片'
#>
[CmdletBinding()]
param(
    [string]$Path = '.',
    [string]$RawExt = 'nef',
    [string]$PickExt = 'jpg',
    [AllowEmptyString()][string]$SidecarExt = 'xmp',
    [string]$RawSourceDir = 'matched_nef',
    [string]$JpgSourceDir = 'matched_jpg',
    [string]$ExifToolPath = '',
    [ValidateSet('Zero', 'Skip')][string]$UnratedAction = 'Zero',
    [string]$ReportPath = '',
    [switch]$SyncTags,
    [switch]$Review,
    [switch]$Interactive,
    [Parameter(DontShow = $true)][hashtable]$RatingSession,
    [switch]$PlanOnly,
    [switch]$DryRun,
    [switch]$PassThru
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'workflow-common.ps1')
if (-not $PSBoundParameters.ContainsKey('Path')) { $Path = $PSScriptRoot }
$timer = [Diagnostics.Stopwatch]::StartNew()
if ($Interactive) { $Review = $true }

function Read-SortAction([bool]$CanMove, [bool]$CanSync) {
    if ($CanMove) { Write-Host 'Y  按预览移动 RAW 和已有 XMP' }
    if ($CanSync) {
        if ($CanMove) { Write-Host 'S  按预览移动，并同步配对 JPG 的星级和标签' }
        else { Write-Host 'S  同步已归类配对的 JPG 星级和标签' }
    }
    Write-Host 'C  保存完整的归类清单 CSV     回车  返回主菜单'
    while ($true) {
        $reply = ([string](Read-Host '选择整理操作')).Trim()
        if ($reply -in '', '0') { return 'Back' }
        if ($CanMove -and $reply -in 'Y','Yes','是') { return 'Move' }
        if ($CanSync -and $reply -eq 'S') { return 'Sync' }
        if ($reply -eq 'C') { return 'Report' }
        Write-Host '请输入上面列出的操作，或按回车返回。'
    }
}

function Convert-Extension([string]$Value) {
    $value = $Value.Trim().TrimStart('.').ToLowerInvariant()
    if ($value -notmatch '^[a-z0-9]+$') { throw "无效扩展名：$Value" }
    return $value
}
function Get-ChildDirectory([string]$Value) {
    $candidate = [IO.Path]::GetFullPath((Join-Path $root $Value))
    $prefix = $root.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    if ($candidate -ne $root -and -not $candidate.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "文件夹必须位于照片目录内：$Value"
    }
    if ([IO.File]::Exists($candidate)) { throw "文件夹位置被文件占用：$candidate" }
    $candidate = Assert-LocalPath $root $candidate
    if ($candidate.Length -gt [IO.Path]::GetPathRoot($candidate).Length) { $candidate = $candidate.TrimEnd('\', '/') }
    return $candidate
}
function Add-IndexedFile($Index, $File) {
    # The scan already checked the parent chain. The directory entry includes the file's attributes.
    if ($File.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "请使用真实文件，不能通过链接处理照片：$($File.FullName)"
    }
    if ($Index.ContainsKey($File.BaseName)) {
        throw "同名文件无法确定匹配，未移动任何文件：$($Index[$File.BaseName].FullName)、$($File.FullName)"
    }
    $Index[$File.BaseName] = $File
}
function Add-Move($Group, $File, [string]$Directory) {
    $target = [IO.Path]::Combine($Directory, $File.Name)
    if ($File.FullName -eq $target) { return }
    if ($existingTargets.ContainsKey($target) -or $reserved.ContainsKey($target)) { $conflicts.Add($target) }
    $reserved[$target] = $true
    $operation = [pscustomobject]@{ From = $File.FullName; To = $target }
    $Group.Add($operation)
}
function Invoke-MoveGroup($Operations, [int]$FirstId) {
    $finished = [Collections.Generic.List[object]]::new()
    try {
        foreach ($operation in $Operations) {
            $directory = [IO.Path]::GetDirectoryName($operation.To)
            if (-not $readyDirectories.ContainsKey($directory)) {
                [IO.Directory]::CreateDirectory($directory) | Out-Null
                $readyDirectories[$directory] = $true
            }
            [IO.File]::Move($operation.From, $operation.To)
            $finished.Add($operation)
            Write-HistoryEvent $history.Writer @{ Type = 'Moved'; Id = $FirstId + $finished.Count - 1 } -Buffered
            Write-Verbose ("{0} -> {1}" -f $operation.From, $operation.To)
        }
    }
    catch {
        $originalError = $_
        for ($index = $finished.Count - 1; $index -ge 0; $index--) {
            $operation = $finished[$index]
            try { [IO.File]::Move($operation.To, $operation.From) }
            catch { Write-Warning "撤回失败，请检查：$($operation.To) -> $($operation.From)。$($_.Exception.Message)" }
        }
        throw $originalError
    }
}
$rawExt = Convert-Extension $RawExt
$pickExt = Convert-Extension $PickExt
$sidecarExt = if ($SidecarExt) { Convert-Extension $SidecarExt } else { '' }
if ($SyncTags -and $sidecarExt -and $sidecarExt -ne 'xmp') {
    throw '-SyncTags 仅支持 -SidecarExt xmp 或空字符串；未移动任何文件。'
}
$pickExtensions = if ($pickExt -in @('jpg', 'jpeg')) { @('jpg', 'jpeg') } else { @($pickExt) }
if ($rawExt -in $pickExtensions -or ($sidecarExt -and ($sidecarExt -eq $rawExt -or $sidecarExt -in $pickExtensions))) {
    throw 'RAW、JPG 和 XMP 的扩展名必须不同。'
}
$rootItem = Get-Item -LiteralPath $Path
if (-not $rootItem.PSIsContainer -or $rootItem.PSProvider.Name -ne 'FileSystem') { throw "不是文件夹：$Path" }
$root = $rootItem.FullName
Write-Host '按星级自动归类 RAW' -ForegroundColor Cyan
Write-Host "正在扫描照片目录：$root"
$reviewGuard = $null
try {
    $scanRoot = Get-ChildDirectory '.'
    $rawSource = Get-ChildDirectory $RawSourceDir
    $jpgSource = Get-ChildDirectory $JpgSourceDir
    $starPaths = @{}
    $starDirectories = @{}
    foreach ($star in 0..5) {
        $starPath = Get-ChildDirectory ([string]$star)
        if ($starPath -eq $rawSource -or $starPath -eq $jpgSource) { throw 'RAW/JPG 来源不能是 0-5 星级文件夹。' }
        $starPaths[$star] = $starPath
        $starDirectories[$starPath] = $true
    }
    $unmatchedSource = Get-ChildDirectory "unmatched_$rawExt"
    $scanDirectories = @($rawSource) + @($starPaths.Values) + @($unmatchedSource, $scanRoot)
    if ($Review -and -not $DryRun -and -not $PlanOnly) {
        $reviewGuard = Start-PhotoReview $scanRoot ($scanDirectories + @($jpgSource)) $ReportPath
    }
    $jpgByBase = @{}
    if ([IO.Directory]::Exists($jpgSource)) {
        foreach ($file in ([IO.DirectoryInfo]::new($jpgSource)).EnumerateFiles()) {
            if (-not ($file.Attributes -band [IO.FileAttributes]::Hidden) -and $file.Extension.TrimStart('.') -in $pickExtensions) {
                Add-IndexedFile $jpgByBase $file
            }
        }
    }
    $rawOnly = $jpgByBase.Count -eq 0
    $explicitUnratedAction = $PSBoundParameters.ContainsKey('UnratedAction')
    if ($rawOnly -and -not $explicitUnratedAction) { $UnratedAction = 'Skip' }
    $rawByBase = @{}
    $sidecarByBase = @{}
    $looseJpg = @{}
    $existingTargets = @{}
    $scanned = @{}
    foreach ($directory in $scanDirectories) {
        if ($scanned.ContainsKey($directory)) { continue }
        $scanned[$directory] = $true
        if (-not [IO.Directory]::Exists($directory)) { continue }
        $isStar = $starDirectories.ContainsKey($directory)
        # Scan RAW and star folders first so a sidecar there takes priority over its copy at the root.
        foreach ($file in ([IO.DirectoryInfo]::new($directory)).EnumerateFileSystemInfos()) {
            if ($isStar) { $existingTargets[$file.FullName] = $true }
            if ($file.Attributes -band [IO.FileAttributes]::Directory) { continue }
            $extension = $file.Extension.TrimStart('.')
            if ($directory -eq $scanRoot -and $extension -in $pickExtensions) {
                $looseJpg[$file.BaseName] = $true
            }
            if ($extension -eq $rawExt) { Add-IndexedFile $rawByBase $file }
            elseif ($sidecarExt -and $extension -eq $sidecarExt -and
                ($directory -ne $scanRoot -or -not $sidecarByBase.ContainsKey($file.BaseName))) {
                Add-IndexedFile $sidecarByBase $file
            }
        }
    }
    $unmatchedFiles = [Collections.Generic.List[IO.FileInfo]]::new()
    $ratedSidecars = [Collections.Generic.List[IO.FileInfo]]::new()
    $pendingPairs = [Collections.Generic.List[string]]::new()
    foreach ($file in ($rawByBase.Values | Sort-Object Name)) {
        $base = $file.BaseName
        if ($jpgByBase.ContainsKey($base)) { continue }
        if ($looseJpg.ContainsKey($base)) { $pendingPairs.Add($file.Name); continue }
        $unmatchedFiles.Add($file)
        if ($sidecarExt -eq 'xmp' -and $sidecarByBase.ContainsKey($base)) { $ratedSidecars.Add($sidecarByBase[$base]) }
    }
    if ($pendingPairs.Count) {
        Write-Warning "有 $($pendingPairs.Count) 张 RAW 在批次根目录有同名 JPG，等待菜单 1 配对。例如 $($pendingPairs[0])。"
    }
    if ($unmatchedFiles.Count) {
        Write-Host "未配对 RAW：$($unmatchedFiles.Count) 张。优先读取同名 XMP 的评分，其次读取 RAW 内嵌评分。"
    }
    $jpgFiles = @($jpgByBase.Values | Sort-Object Name)
    $ratingFiles = $jpgFiles + $unmatchedFiles.ToArray()
    $readJpgRatings = { Read-PhotoJpgRatings $jpgFiles $ExifToolPath $pickExt }
    $readRawRatings = { Read-PhotoRawRatings $unmatchedFiles $ratedSidecars $ExifToolPath }
    $jpgRatings = if ($jpgFiles.Count -and $null -ne $RatingSession) {
        Get-SessionPhotoRatings $RatingSession $jpgSource $pickExt $ExifToolPath $jpgFiles $readJpgRatings
    } else { & $readJpgRatings }
    $rawRatings = if ($rawOnly -and $unmatchedFiles.Count -and $null -ne $RatingSession) {
        $cacheKey = "RAW|${rawExt}|${sidecarExt}|${rawSource}"
        Get-SessionPhotoRatings $RatingSession $scanRoot $cacheKey $ExifToolPath $unmatchedFiles $readRawRatings $scanDirectories 'RAW/XMP'
    } else { & $readRawRatings }
    $ratings = $jpgRatings + $rawRatings
    $groups = [Collections.Generic.List[object]]::new()
    $items = [Collections.Generic.List[object]]::new()
    $missing = [Collections.Generic.List[string]]::new()
    $rejected = [Collections.Generic.List[string]]::new()
    $conflicts = [Collections.Generic.List[string]]::new()
    $reserved = @{}
    $starCounts = @(0, 0, 0, 0, 0, 0)
    $alreadySorted = 0
    $sidecarCount = 0
    $ratingOverrides = @{}
    $syncSidecars = 0
    $syncAlreadySorted = 0
    $unrated = 0
    $explicitZero = 0
    foreach ($ratingFile in $ratingFiles) {
        $base = $ratingFile.BaseName
        $rating = $ratings[$ratingFile.FullName].Rating
        $source = $ratings[$ratingFile.FullName].Source
        $jpg = [string]$jpgByBase[$base].FullName
        $rawFile = $rawByBase[$base]
        $sidecarFile = $sidecarByBase[$base]
        $item = [pscustomobject]@{ BaseName = $base; Jpg = $jpg; Raw = [string]$rawFile.FullName; Sidecar = [string]$sidecarFile.FullName; Rating = $rating; RatingSource = $source; Status = 'Planned'; TargetDirectory = '' }
        $items.Add($item)
        if ($source -eq '未评分') { $unrated++ }
        elseif ($rating -eq 0) { $explicitZero++ }
        if ($rating -eq -1) { $rejected.Add($ratingFile.FullName); $item.Status = 'Rejected'; continue }
        if ($source -eq '未评分' -and ($UnratedAction -eq 'Skip' -or (-not $jpg -and -not $explicitUnratedAction))) {
            $item.Status = 'UnratedSkipped'
            continue
        }
        $starCounts[$rating]++
        if (-not $rawFile) { $missing.Add($ratingFile.FullName); $item.Status = 'MissingRaw'; continue }
        $item.TargetDirectory = $starPaths[$rating]
        $group = [Collections.Generic.List[object]]::new()
        Add-Move $group $rawFile $starPaths[$rating]
        if ($sidecarFile) {
            $before = $group.Count
            Add-Move $group $sidecarFile $starPaths[$rating]
            if ($group.Count -gt $before) { $sidecarCount++ }
        }
        if ($group.Count) { $groups.Add([pscustomobject]@{ Jpg = $jpgByBase[$base]; Name = $ratingFile.Name; Rating = $rating; Moves = $group }) }
        else { $alreadySorted++; $item.Status = 'AlreadySorted' }
        if (($SyncTags -or $Interactive) -and $jpg) {
            $ratingOverrides[$base] = $rating
            if ($sidecarFile) { $syncSidecars++ }
            if (-not $group.Count) { $syncAlreadySorted++ }
        }
    }
    $canSync = $ratingOverrides.Count -gt 0 -and ($sidecarExt -in '', 'xmp')
    $syncFromJpg = $SyncTags -and $canSync
    if ($conflicts.Count) { throw ("存在同名目标，未移动任何文件。请先处理：`n" + ($conflicts -join "`n")) }
    Write-Host "JPG/JPEG：$($jpgFiles.Count)；未配对 RAW：$($unmatchedFiles.Count)；待归类：$($groups.Count)；已在正确星级：$alreadySorted；待移动 XMP：$sidecarCount"
    Write-Host ((0..5 | ForEach-Object { "$_ 星：$($starCounts[$_])" }) -join '；')
    $unratedLabel = if (-not $rawOnly -and -not $explicitUnratedAction -and $unmatchedFiles.Count) { 'JPG 归入 0 星，未配对 RAW 跳过' } else { $UnratedAction }
    Write-Host "未保存星级：$unrated（处理策略：$unratedLabel）；明确 0 星：$explicitZero；拒绝跳过：$($rejected.Count)；缺 RAW：$($missing.Count)"
    if ($unrated -eq $ratingFiles.Count -and $unrated) { Write-Warning '本批文件均未读到已保存的星级。如果已在软件中打星，请将元数据保存到文件后重新预览。' }
    $showAll = $VerbosePreference -ne 'SilentlyContinue' -and $VerbosePreference -ne 'Ignore'
    $missingLimit = if ($showAll) { $missing.Count } else { [Math]::Min($missing.Count, 20) }
    for ($index = 0; $index -lt $missingLimit; $index++) { Write-Warning "没有同名 RAW，跳过：$($missing[$index])" }
    if ($missing.Count -gt $missingLimit) { Write-Host "缺 RAW 的照片共 $($missing.Count) 张，此处列出前 $missingLimit 张；加 -Verbose 可查看全部。" }
    if ($showAll) { foreach ($file in $rejected) { Write-Verbose "拒绝标记 (-1)，保留当前位置：$file" } }
    if ($ReportPath) { Export-PlanCsv $items $ReportPath }
    if ($PlanOnly) {
        [pscustomobject]@{ Root = $root; Items = @($items.ToArray()); Groups = @($groups.ToArray()); Unrated = $unrated; ExplicitZero = $explicitZero; RawOnly = $rawOnly }
        return
    }
    if ($DryRun -or $Review) {
        Write-Host '归类预览：下面列出 RAW/XMP 从当前位置到目标星级文件夹的移动计划。' -ForegroundColor Magenta
        if ($Interactive -and $canSync) {
            Write-Host "可从配对 JPG 同步标签的目标有 $($ratingOverrides.Count) 个 RAW、$syncSidecars 个已有 XMP。选 S 时核对，待写文件先集中备份。"
        }
        elseif ($syncFromJpg) {
            Write-Host "待核对星级和标签：$($ratingOverrides.Count) 个 RAW、$syncSidecars 个已有 XMP。包含 $syncAlreadySorted 组已在正确位置的照片。"
            Write-Host '确认后显示已一致、待写和受阻数。待写文件先集中备份，撤销只还原文件位置。'
        }
        $previewLimit = if ($showAll) { $groups.Count } else { [Math]::Min($groups.Count, 20) }
        for ($index = 0; $index -lt $previewLimit; $index++) {
            $group = $groups[$index]
            $description = "$($group.Name) [$($group.Rating) 星]"
            foreach ($operation in $group.Moves) { $description += "`n  $($operation.From) -> $($operation.To)" }
            if ($index -lt 20) { Write-Host $description } else { Write-Verbose $description }
        }
        if ($groups.Count -gt $previewLimit) { Write-Host "共 $($groups.Count) 组，此处列出前 $previewLimit 组；加 -Verbose 可查看全部。" }
        if ($DryRun) { Write-Host '仅预览，照片保持原位。' }
    }
    if (($SyncTags -or $Interactive) -and $unmatchedFiles.Count) {
        Write-Host '未配对 RAW 按 RAW/XMP 的已保存评分归类。标签同步适用于有配对 JPG 的照片。'
    }
    if ($Interactive -and $reviewGuard) {
        if (-not $groups.Count) { Write-Host '本次没有需要按星级移动的文件。' }
        $choice = Read-SortAction ($groups.Count -gt 0) $canSync
        if ($choice -eq 'Back') { return }
        if ($choice -eq 'Report') {
            if (-not $ReportPath) {
                $report = Join-Path $root ('星级归类清单-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.csv')
                Export-PlanCsv $items $report
            }
            return
        }
        $syncFromJpg = $choice -eq 'Sync'
    }
    if ($reviewGuard -and ($groups.Count -or $syncFromJpg)) {
        $action = if ($syncFromJpg) { '按预览归类并写入星级和标签。' } else { '按预览移动 RAW 和已有 XMP。' }
        $confirmed = Confirm-PhotoReview $reviewGuard $action {
            $currentJpgRatings = & $readJpgRatings
            $currentRawRatings = & $readRawRatings
            $currentRatings = $currentJpgRatings + $currentRawRatings
            foreach ($ratingFile in $ratingFiles) {
                $before = $ratings[$ratingFile.FullName]
                $now = $currentRatings[$ratingFile.FullName]
                if ($now.Rating -ne $before.Rating -or $now.Source -ne $before.Source) {
                    throw "星级已发生变化，请重新预览：$($ratingFile.FullName)"
                }
            }
        } -AlreadyConfirmed:($Interactive -and -not $syncFromJpg)
        $reviewGuard.Dispose()
        $reviewGuard = $null
        if (-not $confirmed) { $DryRun = $true }
    }
    $completed = 0
    $filesMoved = 0
    $readyDirectories = @{}
    $history = $null
    $workflowLock = $null
    $syncResult = $null
    if (-not $DryRun) {
        try {
            if ($groups.Count -or $syncFromJpg) { $workflowLock = Open-WorkflowLock $root }
            if ($groups.Count) {
                # Check again under the writer lock, including directories occupying a file's destination.
                foreach ($directory in $scanned.Keys) {
                    $null = Assert-LocalPath $root $directory
                    if (-not $starDirectories.ContainsKey($directory) -or -not [IO.Directory]::Exists($directory)) { continue }
                    foreach ($target in [IO.Directory]::EnumerateFileSystemEntries($directory)) {
                        if ($reserved.ContainsKey($target)) { throw "目标已存在，请重新预览：$target" }
                    }
                }
                $history = New-MoveHistory $root
            }
            $nextId = 1
            $batchSize = 32
            for ($start = 0; $start -lt $groups.Count; $start += $batchSize) {
                $end = [Math]::Min($groups.Count, $start + $batchSize)
                $firstId = $nextId
                for ($i = $start; $i -lt $end; $i++) {
                    foreach ($move in $groups[$i].Moves) {
                        $source = [IO.FileInfo]::new($move.From)
                        if (-not $source.Exists -or ($source.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                            throw "源文件已变化，请重新预览：$($move.From)"
                        }
                        Write-HistoryEvent $history.Writer @{
                            Type = 'Move'; Id = $nextId; From = $move.From; To = $move.To
                            Length = $source.Length; ModifiedTicks = $source.LastWriteTimeUtc.Ticks
                        } -Buffered
                        $nextId++
                    }
                }
                # An interrupted batch can be recovered by the original v1 undo reader using the intent and file location.
                Flush-HistoryEvents $history.Writer
                for ($i = $start; $i -lt $end; $i++) {
                    $group = $groups[$i]
                    Invoke-MoveGroup $group.Moves $firstId
                    $firstId += $group.Moves.Count
                    $completed++
                    $filesMoved += $group.Moves.Count
                }
                Flush-HistoryEvents $history.Writer
                Write-Progress -Activity '按照片星级自动归类' -Status "$completed / $($groups.Count)" -PercentComplete (100 * $completed / $groups.Count)
            }
            if ($history) { Write-HistoryEvent $history.Writer @{ Type = 'Finished'; Photos = $completed } }
            if ($syncFromJpg) {
                $syncResult = & (Join-Path $PSScriptRoot 'sync-tags-to-nef.ps1') -Path $root -RawExt $RawExt -PickExt $PickExt -JpgSourceDir $JpgSourceDir -ExifToolPath $ExifToolPath -RatingOverrides $ratingOverrides -KeepMissingTags -CentralBackup -WorkflowLockHeld -SkipSidecars:([string]::IsNullOrEmpty($sidecarExt)) -PassThru
            }
        }
        catch {
            $failure = $_
            if ($history) {
                try { Flush-HistoryEvents $history.Writer }
                catch { Write-Warning "无法刷新撤销记录：$($_.Exception.Message)" }
            }
            throw $failure
        }
        finally {
            try {
                if ($history) { $history.Writer.Dispose(); Write-Host "可撤销记录：$($history.Path)" }
            } finally {
                if ($workflowLock) { $workflowLock.Dispose() }
                Write-Progress -Activity '按照片星级自动归类' -Completed
            }
        }
        Write-Host ("完成：归类 {0} 张，移动 {1} 个 RAW/XMP 文件；耗时 {2:N2} 秒。" -f $completed, $filesMoved, $timer.Elapsed.TotalSeconds) -ForegroundColor Green
    }
    if ($PassThru) {
        [pscustomobject]@{
            PickFilesSeen = $jpgFiles.Count; RatingFilesSeen = $ratingFiles.Count; RawOnly = $rawOnly; Planned = $groups.Count; MovedPhotos = $completed
            FilesMoved = $filesMoved; Sidecars = $sidecarCount; AlreadySorted = $alreadySorted
            RawMissing = $missing.Count; Rejected = $rejected.Count; DryRun = [bool]$DryRun
            Unrated = $unrated; ExplicitZero = $explicitZero; UnratedAction = $UnratedAction
            HistoryPath = if ($history) { $history.Path } else { '' }; Sync = $syncResult
            ElapsedSeconds = $timer.Elapsed.TotalSeconds
        }
    }
}
finally {
    if ($reviewGuard) { $reviewGuard.Dispose() }
}
