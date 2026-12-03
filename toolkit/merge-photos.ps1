#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Path = $PSScriptRoot,
    [Parameter(Mandatory = $true)][ValidateSet('StarFolders','Pairs')][string]$Mode,
    [string]$Stars = '1-5',
    [ValidateSet('Flat','ByRating')][string]$Layout = 'Flat',
    [ValidateSet('Copy','Move')][string]$Action = 'Copy',
    [string]$Destination = '',
    [string]$ExifToolPath = '',
    [switch]$Interactive, [switch]$Review, [switch]$DryRun, [switch]$PassThru,
    [Parameter(DontShow = $true)][hashtable]$RatingSession
)
$ErrorActionPreference = 'Stop'
$StudioTransfer = $false
. (Join-Path $PSScriptRoot 'workflow-common.ps1')
. (Join-Path $PSScriptRoot 'merge-transfer.ps1')
$batch = Get-Item -LiteralPath $Path -Force
if (-not $batch.PSIsContainer -or $batch.PSProvider.Name -ne 'FileSystem') { throw "请选择照片批次目录：$Path" }
$root = Assert-LocalPath $batch.FullName $batch.FullName
$photoFolders = @('matched_jpg','matched_nef','unmatched_nef','unmatched_jpg','0','1','2','3','4','5')
$starByDirectory = @{}
foreach ($star in 0..5) { $starByDirectory[[IO.Path]::Combine($root,[string]$star)] = [string]$star }
$pendingFile = Assert-LocalPath $root (Join-Path $root '.raw-star-sorter\merge-pending.json')

function Get-SelectedStars([string]$Selection) {
    $set = [Collections.Generic.SortedSet[int]]::new()
    $normalized = ($Selection.Trim() -replace '[–—－~～]', '-') -replace '\s*-\s*', '-'
    foreach ($part in ($normalized -split '[,，、\s]+')) {
        if ($part -notmatch '^([1-5])(?:-([1-5]))?$') { throw '星级请输入 1 到 5，例如 1-5、2-4 或 1,3,5。' }
        $first = [int]$Matches[1]
        $last = if ($Matches[2]) { [int]$Matches[2] } else { $first }
        if ($first -gt $last) { throw '星级范围请从小到大填写。' }
        foreach ($star in $first..$last) { $null = $set.Add($star) }
    }
    foreach ($star in $set) { [string]$star }
}
function Add-MergeItem($File, [string]$Group) {
    $relative = if ($Group) { [IO.Path]::Combine($Group, $File.Name) } else { $File.Name }
    if ($targets.ContainsKey($relative)) {
        throw "合并后文件名冲突，请先处理这两份文件：$($targets[$relative])、$($File.FullName)"
    }
    $targets[$relative] = $File.FullName
    $list.Add([pscustomobject]@{ From = $File.FullName; Relative = $relative
        Length = $File.Length; Ticks = [string]$File.LastWriteTimeUtc.Ticks })
}
function Get-MergePlan {
    $list = [Collections.Generic.List[object]]::new()
    $targets = @{}
    $pictures = @{}
    $sets = @{}
    $excludedByFolder = @{}
    $jpgOnly = 0
    $rawOnly = 0
    $skippedZero = 0
    $skippedOther = 0
    $selectedPairs = 0
    foreach ($sub in $directories) {
        $dir = Assert-LocalPath $root ([IO.Path]::Combine($root, $sub))
        if ([IO.File]::Exists($dir)) { throw "照片目录位置被文件占用：$dir" }
        if (-not [IO.Directory]::Exists($dir)) { continue }
        $outside = $filterPairs -and $starByDirectory.ContainsKey($dir) -and $sub -notin $selectedStars
        foreach ($file in ([IO.DirectoryInfo]::new($dir)).EnumerateFiles()) {
            if ($file.Extension -notin '.jpg','.jpeg','.nef','.xmp') { continue }
            if ($outside -and $file.Extension -eq '.xmp') { continue }
            if (-not $outside -and ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "请使用实际照片文件：$($file.FullName)" }
            if ($Mode -eq 'StarFolders') {
                Add-MergeItem $file ''
                if ($file.Extension -ne '.xmp') { $pictures[[IO.Path]::Combine($dir,$file.BaseName)] = $true }
                continue
            }
            $key = $file.BaseName
            if ($outside -and ($sub -eq '0' -or -not $excludedByFolder.ContainsKey($key))) {
                $excludedByFolder[$key] = $sub
            }
            if (-not $sets.ContainsKey($key)) {
                $sets[$key] = @{ Jpg = [Collections.Generic.List[IO.FileInfo]]::new()
                    Nef = [Collections.Generic.List[IO.FileInfo]]::new()
                    Xmp = [Collections.Generic.List[IO.FileInfo]]::new() }
            }
            $kind = switch ($file.Extension) { '.nef' { 'Nef' } '.xmp' { 'Xmp' } default { 'Jpg' } }
            $sets[$key][$kind].Add($file)
        }
    }
    $pairs = [Collections.Generic.List[object]]::new()
    $jpgFiles = [Collections.Generic.List[IO.FileInfo]]::new()
    $onlyMatchedJpg = $true
    $jpegDirectory = [IO.Path]::Combine($root, 'matched_jpg')
    foreach ($key in ($sets.Keys | Sort-Object)) {
        $found = $sets[$key]
        if (-not $found.Jpg.Count) { $rawOnly += $found.Nef.Count; continue }
        if (-not $found.Nef.Count) { $jpgOnly += $found.Jpg.Count; continue }
        if ($excludedByFolder.ContainsKey($key)) {
            if ($excludedByFolder[$key] -eq '0') { $skippedZero++ } else { $skippedOther++ }
            continue
        }
        if ($found.Jpg.Count -ne 1 -or $found.Nef.Count -ne 1) {
            $paths = @($found.Jpg.ToArray()) + @($found.Nef.ToArray())
            throw "同名照片有多份，无法确定配对：$($paths.FullName -join '、')"
        }
        $jpg = $found.Jpg[0]
        $nef = $found.Nef[0]
        $pairs.Add([pscustomobject]@{ Jpg = $jpg; Nef = $nef; Sidecars = $found.Xmp })
        $jpgFiles.Add($jpg)
        if ($jpg.DirectoryName -ne $jpegDirectory) { $onlyMatchedJpg = $false }
    }
    if ($needsRatings -and $pairs.Count) {
        $readRatings = { Read-PhotoJpgRatings $jpgFiles $ExifToolPath }
        $ratings = if ($onlyMatchedJpg -and $null -ne $RatingSession) {
            Get-SessionPhotoRatings $RatingSession $jpegDirectory 'jpg' $ExifToolPath $jpgFiles $readRatings
        } else { & $readRatings }
    }
    foreach ($pair in $pairs) {
        $group = ''
        if ($needsRatings) {
            $rating = $ratings[$pair.Jpg.FullName]
            if ($null -eq $rating) { throw "未读到 JPG 星级：$($pair.Jpg.FullName)" }
            if ($rating.Source -eq '未评分') {
                $group = '未评分'
                foreach ($directory in $pair.Nef.DirectoryName, $pair.Jpg.DirectoryName) {
                    if ($starByDirectory.ContainsKey($directory)) { $group = $starByDirectory[$directory]; break }
                }
            } elseif ($rating.Rating -eq -1) { $group = '拒绝' }
            else { $group = [string]$rating.Rating }
            if ($filterPairs -and $group -notin $selectedStars) {
                if ($group -eq '0') { $skippedZero++ } else { $skippedOther++ }
                continue
            }
            if ($Layout -eq 'Flat') { $group = '' }
        }
        $sidecar = $null
        if ($pair.Sidecars.Count -eq 1) { $sidecar = $pair.Sidecars[0] }
        elseif ($pair.Sidecars.Count -gt 1) {
            foreach ($candidate in $pair.Sidecars) {
                if ($candidate.DirectoryName -eq $pair.Nef.DirectoryName) { $sidecar = $candidate; break }
            }
            if (-not $sidecar) { throw "同名 XMP 有多份且均未放在 NEF 旁：$($pair.Sidecars.FullName -join '、')" }
        }
        Add-MergeItem $pair.Jpg $group
        Add-MergeItem $pair.Nef $group
        if ($sidecar) { Add-MergeItem $sidecar $group }
        $selectedPairs++
    }
    [pscustomobject]@{ Items = $list.ToArray(); Photos = $pictures.Count + $selectedPairs
        JpgOnly = $jpgOnly; RawOnly = $rawOnly; SkippedZero = $skippedZero; SkippedOther = $skippedOther }
}

$prompt = $Interactive -or $Review
if ([IO.File]::Exists($pendingFile)) {
    $pending = Read-MergeJournal $pendingFile
    Write-Host "上次移动合并尚未结束。目标 $($pending.Destination)，计划 $($pending.Items.Count) 个文件。"
    if ($DryRun) { return }
    $restore = $false
    if ($prompt) {
        $reply = (Read-Host 'Y 继续移动，R 撤回尚未发布的移动，回车返回菜单').Trim()
        $restore = $reply -eq 'R'
        if (-not $restore -and $reply -notmatch '^(y|yes|是)$') { return }
    } elseif ($Action -ne 'Move' -or ($Destination -and (Resolve-MergeDestination $Destination) -ne $pending.Destination)) {
        throw '请从「3 合并与导出」重新进入合并，继续上次移动。'
    }
    $lock = Open-WorkflowLock $root
    try {
        $current = Read-MergeJournal $pendingFile
        if ($current.Id -ne $pending.Id) { throw '移动记录已经变化，请返回菜单重新查看。' }
        if ($restore) { Restore-UnpublishedMerge $current }
        else {
            Complete-MergeMove $current
            Write-Host "移动已完成，目标文件夹为 $($current.Destination)"
        }
    } finally { $lock.Dispose() }
    return
}
if ($Interactive) {
    $tip = if ($Mode -eq 'Pairs') { '，A=全部配对（含 0 星和未评分）' } else { '' }
    $answer = (Read-Host "选择要合并的星级（回车为 $Stars，可填 4,5 或 2-4$tip）").Trim()
    if ($answer) { $Stars = $answer }
} elseif ($Mode -eq 'Pairs' -and -not $PSBoundParameters.ContainsKey('Stars')) {
    # Calls made before the menu had a rating filter included all pairs.
    $Stars = 'A'
}
$allPairs = $Mode -eq 'Pairs' -and $Stars.Trim() -in 'A','All','全部'
$filterPairs = $Mode -eq 'Pairs' -and -not $allPairs
if (-not $allPairs) { $selectedStars = @(Get-SelectedStars $Stars) }
if ($Interactive) {
    if ($Mode -eq 'Pairs') {
        $answer = (Read-Host '所选配对的放置方式 1=全部放一起，2=按星级分文件夹（回车为 1）').Trim()
        $Layout = switch ($answer) { '2' { 'ByRating' } '1' { 'Flat' } '' { 'Flat' } default { throw '放置方式请输入 1 或 2。' } }
    }
    $answer = (Read-Host '操作 C=复制并保留原位置，M=移动原文件（回车为 C）').Trim()
    $Action = switch ($answer) { 'M' { 'Move' } 'C' { 'Copy' } '' { 'Copy' } default { throw '操作请输入 C 或 M。' } }
}
if ($Mode -eq 'StarFolders') {
    if ($Layout -ne 'Flat') { throw '星级目录合并使用平铺。需要给配对分星级时，请选「3 合并与导出 → 2 按星级合并同名 JPG 和 NEF」。' }
    $directories = $selectedStars
    $defaultName = '星级合并_' + ($directories -join '-')
} else {
    $directories = @('') + $photoFolders
    $defaultName = if ($Layout -eq 'ByRating') { 'JPG和NEF_按星级' } else { 'JPG和NEF_合并' }
    if ($filterPairs) {
        $scopeName = if ($selectedStars.Count -eq 5) { '1-5' } else { $selectedStars -join '+' }
        $defaultName += "_${scopeName}星"
    }
}
$needsRatings = $Mode -eq 'Pairs' -and ($filterPairs -or $Layout -eq 'ByRating')
if ($Interactive) { $Destination = (Read-Host "新目标文件夹（回车使用本批次下的 $defaultName）").Trim().Trim('"') }
if (-not $Destination) { $Destination = $defaultName }
$output = Resolve-MergeDestination $Destination
if (Test-Path -LiteralPath $output) { throw "目标已经存在，请输入一个新的文件夹名：$output" }
$verb = if ($Action -eq 'Move') { '移动' } else { '复制' }
$guard = $null
try {
    Write-Host '正在扫描照片，准备合并预览…'
    if ($prompt -and -not $DryRun) { $guard = Start-PhotoReview $root $directories }
    $plan = Get-MergePlan
    Write-Host "准备$verb $($plan.Photos) 组、$($plan.Items.Count) 个文件到 $output"
    if ($Mode -eq 'Pairs') {
        if ($filterPairs) { Write-Host "已选 $scopeName 星。按 0 星跳过 $($plan.SkippedZero) 组，按其他未选范围跳过 $($plan.SkippedOther) 组。" }
        else { Write-Host '已选全部配对，包含 0 星及未评分。' }
        Write-Host "未配对并保留原位：仅 JPG/JPEG $($plan.JpgOnly) 个，仅 NEF $($plan.RawOnly) 个。"
    }
    if ($prompt -or $DryRun) {
        foreach ($item in ($plan.Items | Select-Object -First 12)) { Write-Host "  $($item.From) -> $($item.Relative)" }
        if ($plan.Items.Count -gt 12) { Write-Host '预览列出前 12 个文件。' }
    }
    if (-not $plan.Items.Count) { Write-Host '没有可合并的文件。' }
    elseif ($guard) {
        $verify = {
            if ($needsRatings) {
                $latest = Get-MergePlan
                $prior = @{}
                foreach ($item in $plan.Items) { $prior[$item.From] = $item.Relative }
                if ($prior.Count -ne $latest.Items.Count) { throw '预览后配对发生变化，请重新预览。' }
                foreach ($item in $latest.Items) {
                    if ($prior[$item.From] -ne $item.Relative) { throw '预览后星级发生变化，请重新预览。' }
                }
            }
        }
        if (-not (Confirm-PhotoReview $guard "$verb 以上文件到新目录。" $verify)) { return }
    }
} finally { if ($guard) { $guard.Dispose() } }
if (-not $DryRun -and $plan.Items.Count) {
    if ($Action -eq 'Copy') { Copy-MergeFiles $plan.Items $output }
    else {
        $lock = Open-WorkflowLock $root
        try {
            if ([IO.File]::Exists($pendingFile)) { throw '已有待继续的移动，请重新进入菜单。' }
            if (Test-Path -LiteralPath $output) { throw "目标已经存在：$output" }
            $journal = [pscustomobject]@{ Version = 1; Id = [Guid]::NewGuid().ToString('N'); Root = $root
                Destination = $output; Items = $plan.Items }
            Save-MergeJournal $journal $pendingFile
            Complete-MergeMove $journal
        } finally { $lock.Dispose() }
    }
    Write-Host "合并完成。已$verb $($plan.Items.Count) 个文件到 $output" -ForegroundColor Green
}
if ($PassThru) {
    [pscustomobject]@{ Photos = $plan.Photos; Files = $plan.Items.Count; Destination = $output
        Action = $Action; JpgOnly = $plan.JpgOnly; RawOnly = $plan.RawOnly; SkippedZero = $plan.SkippedZero
        SkippedOther = $plan.SkippedOther; DryRun = [bool]$DryRun }
}
