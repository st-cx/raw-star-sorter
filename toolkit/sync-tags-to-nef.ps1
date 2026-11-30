#requires -Version 5.1
<#
.SYNOPSIS
    将 matched_jpg 中每张 JPG/JPEG 的标签独立同步到星级目录的同名 RAW。
.DESCRIPTION
    默认每批 200 张，共用一个 ExifTool 进程，用 -execute 分隔每张照片。
    仅同步星级、颜色标签、关键字和文字说明，已有 XMP 侧车同时更新。
    不复制相机、镜头、画质或 Camera Raw 调色参数。预览不需要 ExifTool。
    缺失的源标签默认清除目标旧标签；-KeepMissingTags 可保留旧标签。
.EXAMPLE
    .\sync-tags-to-nef.ps1 -Path 'D:\照片' -DryRun
.EXAMPLE
    .\sync-tags-to-nef.ps1 -BatchSize 200 -KeepBackup
#>
[CmdletBinding()]
param(
    [string]$Path = '.',
    [string]$RawExt = 'nef',
    [string]$PickExt = 'jpg',
    [string]$JpgSourceDir = 'matched_jpg',
    [string[]]$StarFolders = @('0', '1', '2', '3', '4', '5'),
    [ValidateRange(1, 1000)][int]$BatchSize = 200,
    [string]$ExifToolPath = '',
    [string]$ReportPath = '',
    [switch]$DryRun,
    [switch]$CheckSync,
    [switch]$KeepBackup,
    [switch]$CentralBackup,
    [switch]$WorkflowLockHeld,
    [switch]$KeepMissingTags,
    [switch]$SkipSidecars,
    [switch]$RatingFromFolder,
    [hashtable]$RatingOverrides,
    [switch]$PassThru
)
$ErrorActionPreference = 'Stop'
if (-not $PSBoundParameters.ContainsKey('Path')) { $Path = $PSScriptRoot }
$timer = [Diagnostics.Stopwatch]::StartNew()
if ($CentralBackup -and $KeepBackup) { throw '集中备份与原位备份不能同时启用。' }
$compareTargets = $CentralBackup -and $KeepMissingTags -and $PSBoundParameters.ContainsKey('RatingOverrides')
if ($CheckSync -and ($DryRun -or -not $compareTargets)) {
    throw '只读核对 -CheckSync 需要 -CentralBackup、-KeepMissingTags 和显式 -RatingOverrides；普通 -DryRun 用于查看匹配清单。'
}
if ($CentralBackup) { . (Join-Path $PSScriptRoot 'metadata-backup.ps1') }
else { . (Join-Path $PSScriptRoot 'workflow-common.ps1') }
if ($PSBoundParameters.ContainsKey('RatingOverrides')) {
    if ($RatingFromFolder) { throw '不能同时使用文件夹星级和已读取的照片星级。' }
    foreach ($value in $RatingOverrides.Values) {
        if ([string]$value -notmatch '^[0-5]$') { throw '指定星级必须是 0-5 的整数。' }
    }
}
function Convert-Extension([string]$Value) {
    $value = $Value.Trim().TrimStart('.').ToLowerInvariant()
    if ($value -notmatch '^[a-z0-9]+$') { throw "无效扩展名：$Value" }
    return $value
}
function Get-ChildDirectory([string]$Value) {
    $candidate = Assert-LocalPath $root (Join-Path $root $Value)
    if ([IO.File]::Exists($candidate)) { throw "文件夹位置被文件占用：$candidate" }
    return $candidate
}
function Get-SyncBlockReason([string]$Target) {
    $reasons = [Collections.Generic.List[string]]::new()
    try {
        $attributes = [IO.File]::GetAttributes($Target)
        if ($attributes -band [IO.FileAttributes]::ReadOnly) { $reasons.Add('目标为只读') }
        if ($attributes -band [IO.FileAttributes]::ReparsePoint) { $reasons.Add('目标为链接') }
        $temporary = $Target + '_exiftool_tmp'
        $entry = [IO.FileInfo]::new($temporary)
        if ([int]$entry.Attributes -ne -1) {
            $reason = '已有 ExifTool 临时文件，已保留'
            if (-not ($entry.Attributes -band ([IO.FileAttributes]::Directory -bor [IO.FileAttributes]::ReparsePoint))) {
                try {
                    $probe = [IO.File]::Open($temporary, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None)
                    $probe.Dispose()
                }
                catch {
                    $code = $_.Exception.GetBaseException().HResult -band 65535
                    if ($code -in 32, 33) { $reason = 'ExifTool 临时文件正在被占用，已保留' }
                    else { $reason = '已有 ExifTool 临时文件，无法核实占用状态，已保留' }
                }
            }
            $reasons.Add("$reason（$temporary）")
        }
    }
    catch { $reasons.Add("无法检查目标或临时文件：$($_.Exception.GetBaseException().Message)") }
    return ($reasons -join '，')
}
function Add-SyncDetail($Row, [string]$Message) {
    if ($Row.Detail) { $Row.Detail += ' | ' }
    $Row.Detail += $Message
}
function Update-SyncStatus($Row) {
    $states = @($Row.RawStatus, $Row.SidecarStatus)
    if ('Blocked' -in $states -or 'Failed' -in $states) { $Row.Status = 'Failed' }
    elseif ('Unconfirmed' -in $states) { $Row.Status = 'Unconfirmed' }
    elseif ('NotWritten' -in $states) { $Row.Status = 'NotWritten' }
    elseif ('Planned' -in $states) { $Row.Status = 'Planned' }
    else { $Row.Status = 'Success' }
}
function Test-WriteTarget($Pair, [string]$Kind) {
    $statusField = $Kind + 'Status'
    if ($Pair.Result.$statusField -ne 'Planned') { return $false }
    $block = Get-SyncBlockReason $Pair.$Kind
    if ($block) {
        $Pair.Result.$statusField = 'Blocked'
        Add-SyncDetail $Pair.Result ("${Kind}：$block")
        Update-SyncStatus $Pair.Result
        return $false
    }
    return $true
}
$rawExt = Convert-Extension $RawExt
$pickExt = Convert-Extension $PickExt
$pickExtensions = if ($pickExt -in @('jpg', 'jpeg')) { @('jpg', 'jpeg') } else { @($pickExt) }
if ($rawExt -in $pickExtensions -or $rawExt -eq 'xmp') { throw 'RAW 扩展名不能与 JPG/JPEG 或 XMP 相同。' }
$rootItem = Get-Item -LiteralPath $Path
if (-not $rootItem.PSIsContainer -or $rootItem.PSProvider.Name -ne 'FileSystem') { throw "不是文件夹：$Path" }
$root = $rootItem.FullName
$jpgSource = Get-ChildDirectory $JpgSourceDir
if (-not [IO.Directory]::Exists($jpgSource)) { throw "未找到 $jpgSource。请先执行匹配分类和星级替换。" }
Write-Host 'JPG/JPEG 标签同步到 RAW' -ForegroundColor Cyan
Write-Host "正在匹配 JPG、RAW 和已有 XMP。照片目录：$root"
$rawByBase = @{}
$starNames = @{}
foreach ($star in $StarFolders) {
    if (-not $star -or $star -in @('.', '..') -or $star.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0) {
        throw "无效星级文件夹名称：$star"
    }
    if ($starNames.ContainsKey($star)) { throw "星级文件夹重复：$star" }
    if ($RatingFromFolder -and $star -notmatch '^[0-5]$') { throw '-RatingFromFolder 只支持名称为 0 到 5 的文件夹。' }
    $starNames[$star] = $true
    $starPath = Get-ChildDirectory $star
    if ($starPath -eq $jpgSource) { throw 'JPG 来源不能是星级文件夹。' }
    if (-not [IO.Directory]::Exists($starPath)) { continue }
    $localSidecars = @{}
    $localRaw = [Collections.Generic.List[object]]::new()
    foreach ($file in Get-ChildItem -LiteralPath $starPath -File -Force) {
        $extension = $file.Extension.TrimStart('.').ToLowerInvariant()
        if ($extension -ne $rawExt -and ($SkipSidecars -or $extension -ne 'xmp')) { continue }
        if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "不能通过链接处理照片：$($file.FullName)" }
        if ($extension -eq $rawExt) { $localRaw.Add($file) }
        else { $localSidecars[$file.BaseName] = $file.FullName }
    }
    foreach ($file in $localRaw) {
        if ($rawByBase.ContainsKey($file.BaseName)) {
            throw "多个星级中存在同名 RAW，未写入任何标签：$($rawByBase[$file.BaseName].Raw)、$($file.FullName)"
        }
        $sidecar = if (-not $SkipSidecars -and $localSidecars.ContainsKey($file.BaseName)) { $localSidecars[$file.BaseName] } else { '' }
        $rawByBase[$file.BaseName] = [pscustomobject]@{ Raw = $file.FullName; Star = $star; Sidecar = $sidecar }
    }
}
$jpgByBase = @{}
foreach ($file in Get-ChildItem -LiteralPath $jpgSource -File) {
    if ($file.Extension.TrimStart('.') -notin $pickExtensions) { continue }
    if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "不能通过链接处理照片：$($file.FullName)" }
    if ($jpgByBase.ContainsKey($file.BaseName)) {
        throw "同名 JPG/JPEG 有多个标签来源，未写入任何标签：$($jpgByBase[$file.BaseName].FullName)、$($file.FullName)"
    }
    $jpgByBase[$file.BaseName] = $file
}
$pairs = [Collections.Generic.List[object]]::new()
$results = [Collections.Generic.List[object]]::new()
$missing = 0
$duplicates = 0
foreach ($base in $jpgByBase.Keys) {
    if ($PSBoundParameters.ContainsKey('RatingOverrides') -and -not $RatingOverrides.ContainsKey($base)) { continue }
    $jpg = $jpgByBase[$base]
    if (-not $rawByBase.ContainsKey($base)) {
        if ($base -match '^(.*)__dup\d+$' -and $jpgByBase.ContainsKey($Matches[1])) { $duplicates++ }
        else {
            $missing++
            if ($missing -le 20) { Write-Warning "没有对应 RAW，跳过：$($jpg.Name)" }
            else { Write-Verbose "没有对应 RAW，跳过：$($jpg.Name)" }
            $results.Add([pscustomobject]@{ Jpg = $jpg.FullName; Raw = ''; Sidecar = ''; Status = 'MissingRaw'; RawStatus = 'Missing'; SidecarStatus = 'Absent'; Detail = '没有同名 RAW'; RawBackup = ''; SidecarBackup = '' })
        }
        continue
    }
    $raw = $rawByBase[$base]
    $result = [pscustomobject]@{ Jpg = $jpg.FullName; Raw = $raw.Raw; Sidecar = $raw.Sidecar; Status = 'Planned'; RawStatus = 'Planned'
        SidecarStatus = if ($raw.Sidecar) { 'Planned' } else { 'Absent' }; Detail = ''; RawBackup = ''; SidecarBackup = '' }
    $pairs.Add([pscustomobject]@{ Jpg = $jpg.FullName; Raw = $raw.Raw; Sidecar = $raw.Sidecar; Star = $raw.Star; Result = $result })
    $results.Add($result)
}
Write-Host "匹配：$($pairs.Count) 张；缺 RAW：$missing 张；旧 __dup 副本：$duplicates 张；每批：$BatchSize 张"
if ($missing -gt 20) { Write-Host '已显示前 20 个缺少 RAW 的文件名，使用 -Verbose 可查看全部。' }
if ($RatingFromFolder) { Write-Host '星级来源：0-5 文件夹；其他标签来源：JPG/JPEG。' }
else { Write-Host '星级和其他标签来源：JPG/JPEG 元数据。' }
$successful = 0
$failed = 0
$report = ''
$reportCreated = $false
$alreadyTargets = 0
$writeCandidates = 0
$blockedAtPreview = 0
if ($DryRun) {
    Write-Host '预览模式：不写标签、不创建报告，也不要求安装 ExifTool。' -ForegroundColor Magenta
    $displayCount = if ($VerbosePreference -eq 'SilentlyContinue') { [Math]::Min(20, $pairs.Count) } else { $pairs.Count }
    for ($index = 0; $index -lt $displayCount; $index++) {
        $pair = $pairs[$index]
        $description = "{0} -> {1}" -f $pair.Jpg, $pair.Raw
        if ($pair.Sidecar) { $description += " + $($pair.Sidecar)" }
        if ($index -lt 20) { Write-Host "  $description" } else { Write-Verbose $description }
    }
    if ($pairs.Count -gt 20) { Write-Host '其余项目可加 -Verbose 查看。' }
}
elseif ($pairs.Count) {
    # 支持 PATH 中的工具，也支持将便携版 exiftool.exe 放在脚本旁。
    if ($ExifToolPath) { $tool = (Get-Item -LiteralPath $ExifToolPath).FullName }
    elseif ([IO.File]::Exists((Join-Path $PSScriptRoot 'tools\exiftool\exiftool.exe'))) { $tool = Join-Path $PSScriptRoot 'tools\exiftool\exiftool.exe' }
    elseif ([IO.File]::Exists((Join-Path $PSScriptRoot 'exiftool.exe'))) { $tool = Join-Path $PSScriptRoot 'exiftool.exe' }
    else {
        $command = Get-Command exiftool -CommandType Application -ErrorAction SilentlyContinue
        if (-not $command) { throw '未找到 ExifTool。可将便携版 exiftool.exe 和 exiftool_files 放在脚本旁，或使用 -ExifToolPath 指定。' }
        $tool = $command.Source
    }
    $backupLock = $null
    $tags = @('xmp:Rating', 'xmp:RatingPercent', 'xmp:Label', 'xmp:Subject', 'xmp:HierarchicalSubject',
        'xmp:Description', 'xmp:Title', 'xmp:Creator', 'xmp:Rights', 'iptc:Keywords')
    try {
        if (-not $CheckSync) {
            $report = if ($ReportPath) { [IO.Path]::GetFullPath($ReportPath) } else {
                Join-Path $root ('标签同步结果-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.csv')
            }
            if (Test-Path -LiteralPath $report) { throw "结果报告已经存在，请指定新文件名：$report" }
            if (-not [IO.Directory]::Exists([IO.Path]::GetDirectoryName($report))) { throw "报告文件夹不存在：$report" }
            $results | Export-Csv -LiteralPath $report -NoTypeInformation -Encoding UTF8 -NoClobber
            $reportCreated = $true
            if ($CentralBackup -and -not $WorkflowLockHeld) { $backupLock = Open-WorkflowLock $root }
        }
        $matching = @{}
        if ($compareTargets) {
            . (Join-Path $PSScriptRoot 'sync-comparison.ps1')
            Write-Host "正在核对 $($pairs.Count) 组 JPG 与 RAW、已有 XMP 的同步字段。"
            $matching = Get-MatchingSyncTargets $pairs $RatingOverrides $tool
        }
        $pendingPairs = [Collections.Generic.List[object]]::new()
        foreach ($pair in $pairs) {
            $needsWrite = $false
            foreach ($kind in 'Raw', 'Sidecar') {
                $target = $pair.$kind
                if (-not $target) { continue }
                if ($matching.ContainsKey($target)) {
                    $pair.Result.($kind + 'Status') = 'AlreadySynced'
                    $alreadyTargets++
                }
                elseif (Test-WriteTarget $pair $kind) { $needsWrite = $true; $writeCandidates++ }
                else { $blockedAtPreview++ }
            }
            Update-SyncStatus $pair.Result
            if ($needsWrite) { $pendingPairs.Add($pair) }
        }
        Write-Host "目标文件：已一致 $alreadyTargets；待写 $writeCandidates；受阻 $blockedAtPreview。"
        if ($CheckSync) { Write-Host '只读核对完成。' }
        elseif ($pendingPairs.Count) {
            if ($CentralBackup) {
                Write-Host "开始检查修改前备份，共 $($pendingPairs.Count) 组、$writeCandidates 个待写文件。首次备份需要复制完整文件。"
                $backupRoot = Get-MetadataBackupRoot $root
                $ready = 0
                $nextUpdate = 0L
                try {
                    foreach ($pair in $pendingPairs) {
                        if ($timer.ElapsedMilliseconds -ge $nextUpdate) {
                            Write-Progress -Id 2 -Activity '准备修改前备份' -Status "已就绪 $ready / $($pendingPairs.Count) 组" -PercentComplete (100 * $ready / $pendingPairs.Count)
                            $nextUpdate = $timer.ElapsedMilliseconds + 500
                        }
                        foreach ($kind in 'Raw', 'Sidecar') {
                            if ($pair.Result.($kind + 'Status') -eq 'Planned') {
                                $pair.Result.($kind + 'Backup') = Save-MetadataBackup $root $pair.$kind $backupRoot
                            }
                        }
                        $ready++
                    }
                }
                finally { Write-Progress -Id 2 -Activity '准备修改前备份' -Completed }
                Write-Host "已核对 $ready 组修改前备份，备份位置：$backupRoot"
            }
            $batches = [int][Math]::Ceiling($pendingPairs.Count / [double]$BatchSize)
            Write-Host "开始写入标签，共 $batches 批，每批最多 $BatchSize 组。"
            for ($offset = 0; $offset -lt $pendingPairs.Count; $offset += $BatchSize) {
                $count = [Math]::Min($BatchSize, $pendingPairs.Count - $offset)
                $batchNumber = [int]($offset / $BatchSize) + 1
                $argumentFile = [IO.Path]::GetTempFileName()
                $errorFile = [IO.Path]::GetTempFileName()
                $writer = $null
                $submitted = [Collections.Generic.List[object]]::new()
                try {
                    $writer = [IO.StreamWriter]::new($argumentFile, $false, [Text.UTF8Encoding]::new($false))
                    for ($i = $offset; $i -lt $offset + $count; $i++) {
                        $pair = $pendingPairs[$i]
                        $destinations = [Collections.Generic.List[string]]::new()
                        foreach ($kind in 'Raw', 'Sidecar') {
                            # An editor can acquire a file or leave a temporary while backups are being made.
                            if (-not (Test-WriteTarget $pair $kind)) { continue }
                            $target = $pair.$kind
                            $destinations.Add($target)
                            $submitted.Add([pscustomobject]@{ Path = $target; Row = $pair.Result; Field = $kind + 'Status'
                                Time = [IO.File]::GetLastWriteTimeUtc($target); Attributes = [IO.File]::GetAttributes($target) })
                        }
                        if (-not $destinations.Count) { continue }
                        $writer.WriteLine('-charset')
                        $writer.WriteLine('filename=UTF8')
                        $writer.WriteLine('-P')
                        if (-not $KeepBackup) { $writer.WriteLine('-overwrite_original') }
                        $writer.WriteLine('-efile')
                        $writer.WriteLine($errorFile)
                        if (-not $KeepMissingTags) { foreach ($tag in $tags) { $writer.WriteLine('-' + $tag + '=') } }
                        $writer.WriteLine('-tagsFromFile')
                        $writer.WriteLine($pair.Jpg)
                        if (-not $RatingFromFolder) { $writer.WriteLine('-xmp:Rating<IFD0:Rating') }
                        foreach ($tag in $tags) { $writer.WriteLine('-' + $tag) }
                        if ($RatingFromFolder -or $PSBoundParameters.ContainsKey('RatingOverrides')) {
                            $effectiveRating = if ($RatingFromFolder) { [int]$pair.Star } else { [int]$RatingOverrides[[IO.Path]::GetFileNameWithoutExtension($pair.Jpg)] }
                            $writer.WriteLine('-xmp:Rating=' + $effectiveRating)
                            $writer.WriteLine('-xmp:RatingPercent=' + @(0, 1, 25, 50, 75, 99)[$effectiveRating])
                        }
                        foreach ($target in $destinations) { $writer.WriteLine($target) }
                        $writer.WriteLine('-execute')
                    }
                    $writer.Dispose()
                    $writer = $null
                    if ($submitted.Count) {
                        Write-Progress -Activity '同步标签' -Status "第 $batchNumber / $batches 批" -PercentComplete (100 * $offset / $pendingPairs.Count)
                        $nativePreference = $ErrorActionPreference
                        $restoreErrors = @{}
                        try {
                            $ErrorActionPreference = 'Continue'
                            $output = @(& $tool -charset filename=UTF8 -@ $argumentFile 2>&1)
                            $exitCode = $LASTEXITCODE
                        }
                        finally {
                            $ErrorActionPreference = $nativePreference
                            # ExifTool replaces files. Preserve hidden attributes even on partial native failures.
                            foreach ($item in $submitted) {
                                try {
                                    $attributes = [IO.File]::GetAttributes($item.Path)
                                    $expected = $item.Attributes -bor ($attributes -band [IO.FileAttributes]::ReadOnly)
                                    if ($attributes -ne $expected) { [IO.File]::SetAttributes($item.Path, $expected) }
                                }
                                catch { $restoreErrors[$item.Path] = $_.Exception.GetBaseException().Message }
                            }
                        }
                        $errorPaths = @{}
                        foreach ($line in [IO.File]::ReadAllLines($errorFile, [Text.Encoding]::UTF8)) {
                            if ($line.Trim()) { $errorPaths[[IO.Path]::GetFullPath($line.Trim())] = $true }
                        }
                        $known = @{}
                        foreach ($item in $submitted) { $known[$item.Path] = $true }
                        $unconfirmed = $exitCode -ne 0 -and -not $errorPaths.Count
                        foreach ($pathWithError in $errorPaths.Keys) {
                            if (-not $known.ContainsKey($pathWithError)) { $unconfirmed = $true }
                        }
                        $diagnosticJpg = ''
                        $writtenInBatch = 0
                        foreach ($item in $submitted) {
                            $row = $item.Row
                            $statusField = $item.Field
                            if ($unconfirmed -or $errorPaths.ContainsKey($item.Path)) {
                                $row.$statusField = if ($unconfirmed) { 'Unconfirmed' } else { 'Failed' }
                                if (-not $diagnosticJpg) {
                                    $diagnosticJpg = $row.Jpg
                                    Add-SyncDetail $row ("第 $batchNumber 批 ExifTool 退出码 $exitCode。" + ($output -join ' | '))
                                }
                                elseif ($diagnosticJpg -ne $row.Jpg) { Add-SyncDetail $row "第 $batchNumber 批的完整诊断见 $diagnosticJpg 的结果行。" }
                            }
                            else {
                                try {
                                    [IO.File]::SetLastWriteTimeUtc($item.Path, $item.Time)
                                    $row.$statusField = 'Written'
                                }
                                catch {
                                    $row.$statusField = 'Unconfirmed'
                                    Add-SyncDetail $row ("无法恢复修改时间 {0}：{1}" -f $item.Path, $_.Exception.GetBaseException().Message)
                                }
                            }
                            if ($restoreErrors.ContainsKey($item.Path)) {
                                if ($row.$statusField -eq 'Written') { $row.$statusField = 'Unconfirmed' }
                                Add-SyncDetail $row ("无法恢复文件属性 {0}：{1}" -f $item.Path, $restoreErrors[$item.Path])
                            }
                            if ($row.$statusField -eq 'Written') { $writtenInBatch++ }
                            Update-SyncStatus $row
                            if ($unconfirmed -and $row.Status -eq 'Unconfirmed') { $row.Status = 'Failed' }
                        }
                        if ($exitCode -ne 0 -or $errorPaths.Count -or $writtenInBatch -lt $submitted.Count) {
                            $sample = $output | Where-Object { [string]$_ -match '^\s*(Error|Warning):' } | Select-Object -First 1
                            Write-Warning "第 $batchNumber 批出现错误。$sample 完整诊断见结果报告 $report"
                        }
                        else { Write-Host "第 $batchNumber / $batches 批已写 $writtenInBatch 个文件。" -ForegroundColor Green }
                    }
                }
                catch {
                    foreach ($item in $submitted) {
                        $statusField = $item.Field
                        if ($item.Row.$statusField -eq 'Planned') {
                            $item.Row.$statusField = 'Unconfirmed'
                            Add-SyncDetail $item.Row $_.Exception.Message
                            Update-SyncStatus $item.Row
                        }
                    }
                    throw
                }
                finally {
                    if ($writer) { $writer.Dispose() }
                    [IO.File]::Delete($argumentFile)
                    [IO.File]::Delete($errorFile)
                }
                $results | Export-Csv -LiteralPath $report -NoTypeInformation -Encoding UTF8
            }
        }
    }
    catch {
        foreach ($pair in $pairs) {
            foreach ($kind in 'Raw', 'Sidecar') {
                if ($pair.Result.($kind + 'Status') -eq 'Planned') {
                    $pair.Result.($kind + 'Status') = 'NotWritten'
                    Add-SyncDetail $pair.Result $_.Exception.Message
                }
            }
            Update-SyncStatus $pair.Result
        }
        throw
    }
    finally {
        if ($backupLock) { $backupLock.Dispose() }
        if (-not $CheckSync) { Write-Progress -Activity '同步标签' -Completed }
        if ($reportCreated) {
            $results | Export-Csv -LiteralPath $report -NoTypeInformation -Encoding UTF8
            Write-Host "结果报告：$report"
        }
    }
}
else { Write-Host '没有需要同步的匹配对。' -ForegroundColor Yellow }
$targetCounts = @{ Planned = 0; Blocked = 0; AlreadySynced = 0; Written = 0; Failed = 0; Unconfirmed = 0; NotWritten = 0 }
foreach ($pair in $pairs) {
    foreach ($state in $pair.Result.RawStatus, $pair.Result.SidecarStatus) {
        if ($targetCounts.ContainsKey($state)) { $targetCounts[$state]++ }
    }
    if ($pair.Result.Status -eq 'Success') { $successful++ }
    elseif ($pair.Result.Status -in 'Failed', 'Unconfirmed', 'NotWritten') { $failed++ }
}
if (-not $DryRun -and -not $CheckSync) {
    Write-Host ("成功 {0} 张；失败或未确认 {1} 张。目标文件：本次已写 {2}，已一致 {3}，受阻 {4}。" -f $successful, $failed, $targetCounts.Written, $targetCounts.AlreadySynced, $targetCounts.Blocked)
}
if ($PassThru) {
    $summary = [pscustomobject]@{
        Pairs = $pairs.Count; Successful = $successful; Failed = $failed; MissingRaw = $missing
        SkippedDuplicates = $duplicates; DryRun = [bool]$DryRun; CheckSync = [bool]$CheckSync; ReportPath = $report
        TargetCount = ($targetCounts.Values | Measure-Object -Sum).Sum; PendingTargets = $targetCounts.Planned
        AlreadySyncedTargets = $targetCounts.AlreadySynced; BlockedTargets = $targetCounts.Blocked
        WrittenTargets = $targetCounts.Written; FailedTargets = $targetCounts.Failed; UnconfirmedTargets = $targetCounts.Unconfirmed
        ElapsedSeconds = $timer.Elapsed.TotalSeconds
    }
    if ($CheckSync) { $summary | Add-Member -NotePropertyName TargetResults -NotePropertyValue $results.ToArray() }
    $summary
}
if ($failed -and -not $CheckSync) { throw "有 $failed 张照片同步失败或未确认；请查看报告后重试。" }
