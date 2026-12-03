#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Path = $PSScriptRoot,
    [Parameter(Mandatory = $true)][string]$Destination,
    [ValidateRange(0, 5)][int]$MinRating = 4,
    [ValidateSet('Jpg', 'Raw', 'Both')][string]$Format = 'Both',
    [string]$RawExt = 'nef',
    [string]$RawSourceDir = 'matched_nef',
    [string]$ExifToolPath = '',
    [switch]$DryRun,
    [switch]$Review,
    [switch]$PassThru,
    [Parameter(DontShow = $true)][hashtable]$RatingSession
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'workflow-common.ps1')
function Assert-ExportDestination([string]$ParentPath, [string]$OutputPath) {
    if (Test-Path -LiteralPath $OutputPath) { throw "请指定一个尚不存在的新导出文件夹：$OutputPath" }
    if (-not [IO.Directory]::Exists($ParentPath)) { throw "导出目录的上一级不存在：$ParentPath" }
    $null = Assert-LocalPath $ParentPath $OutputPath
}
function Get-ExportPlan([hashtable]$Session) {
    $sessionOptions = @{}
    if ($null -ne $Session) { $sessionOptions.RatingSession = $Session }
    & (Join-Path $PSScriptRoot 'sort-by-rating.ps1') -Path $Path -RawExt $RawExt -RawSourceDir $RawSourceDir -ExifToolPath $ExifToolPath -UnratedAction Skip -PlanOnly @sessionOptions
}
$interactiveReview = $Review -and -not $DryRun
$reviewGuard = $null
Write-Host '正在读取星级，准备精选导出清单…'
try {
    if ($interactiveReview) {
        $reviewDirectories = @('matched_jpg', $RawSourceDir, ('unmatched_' + $RawExt.TrimStart('.')), '0', '1', '2', '3', '4', '5')
        $reviewGuard = Start-PhotoReview (Get-Item -LiteralPath $Path).FullName $reviewDirectories
    }
    $plan = Get-ExportPlan $RatingSession
    $destinationPath = [IO.Path]::GetFullPath($Destination)
    $parent = [IO.Path]::GetDirectoryName($destinationPath)
    Assert-ExportDestination $parent $destinationPath
    foreach ($reserved in @('0', '1', '2', '3', '4', '5', 'matched_jpg', $RawSourceDir, ('unmatched_' + $RawExt.TrimStart('.')), 'unmatched_nef', '.raw-star-sorter')) {
        $reservedPath = [IO.Path]::GetFullPath((Join-Path $plan.Root $reserved))
        if ($destinationPath -eq $reservedPath -or $destinationPath.StartsWith($reservedPath + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw '请将精选照片导出到独立的新文件夹。'
        }
    }
    $copies = [Collections.Generic.List[object]]::new()
    $targets = @{}
    $photos = 0
    foreach ($item in $plan.Items) {
        if ($item.RatingSource -eq '未评分' -or $item.Rating -lt $MinRating) { continue }
        if (($Format -eq 'Jpg' -and -not $item.Jpg) -or ($Format -ne 'Jpg' -and -not $item.Raw)) { continue }
        $photos++
        $sources = [Collections.Generic.List[string]]::new()
        if ($Format -ne 'Raw' -and $item.Jpg) { $sources.Add($item.Jpg) }
        if ($Format -ne 'Jpg') {
            $sources.Add($item.Raw)
            if ($item.Sidecar) { $sources.Add($item.Sidecar) }
        }
        foreach ($source in $sources) {
            $target = [IO.Path]::Combine($destinationPath, [IO.Path]::GetFileName($source))
            if ($targets.ContainsKey($target)) { throw "导出文件同名：$target" }
            $targets[$target] = $true
            $copies.Add([pscustomobject]@{ From = $source; To = $target })
        }
    }
    Write-Host "精选导出：$MinRating 星及以上；格式：$Format；照片：$photos；文件：$($copies.Count)"
    if ($plan.RawOnly -and $Format -eq 'Jpg') { Write-Host '本批仅有 RAW，请选择 RAW+XMP 格式导出。' }
    Write-Host "导出至：$destinationPath"
    if ($DryRun -or $interactiveReview) {
        for ($i = 0; $i -lt $copies.Count; $i++) {
            $copy = $copies[$i]
            if ($i -lt 20) { Write-Host "  $($copy.From) -> $($copy.To)" }
            elseif ($VerbosePreference -ne 'SilentlyContinue') { Write-Verbose "$($copy.From) -> $($copy.To)" }
            else { break }
        }
        if ($copies.Count -gt 20 -and $VerbosePreference -eq 'SilentlyContinue') { Write-Host '预览显示前 20 个文件，添加 -Verbose 可查看全部。' }
    }
    if ($interactiveReview -and $copies.Count) {
        $verifyRatings = {
            $latest = Get-ExportPlan
            if ($latest.Items.Count -ne $plan.Items.Count) { throw '预览后照片清单发生变化，请重新预览。' }
            $previewByName = @{}
            foreach ($item in $plan.Items) { $previewByName[$item.BaseName] = $item }
            foreach ($item in $latest.Items) {
                $old = $previewByName[$item.BaseName]
                if (-not $old -or $item.Rating -ne $old.Rating -or $item.RatingSource -ne $old.RatingSource -or
                    $item.Jpg -ne $old.Jpg -or $item.Raw -ne $old.Raw -or $item.Sidecar -ne $old.Sidecar -or $item.Status -ne $old.Status) {
                    throw "预览后照片星级或对应文件发生变化，请重新预览：$($item.BaseName)"
                }
            }
        }
        if (-not (Confirm-PhotoReview $reviewGuard '复制精选照片' $verifyRatings)) { return }
        # The destination can be outside the watched photo batch.
        Assert-ExportDestination $parent $destinationPath
    }
}
finally { if ($reviewGuard) { $reviewGuard.Dispose() } }
$copied = 0
if (-not $DryRun -and $copies.Count) {
    # Stage in a unique sibling directory; publish only a complete copy set, never overwrite.
    $stage = Join-Path $parent ('.raw-star-export-' + [Guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($stage) | Out-Null
    $progressTimer = [Diagnostics.Stopwatch]::StartNew()
    try {
        foreach ($copy in $copies) {
            if ($copied -eq 0 -or $progressTimer.ElapsedMilliseconds -ge 350) {
                Write-Progress -Activity '复制精选照片' -Status "$copied / $($copies.Count)" -PercentComplete (100 * $copied / $copies.Count)
                $progressTimer.Restart()
            }
            [IO.File]::Copy($copy.From, [IO.Path]::Combine($stage, [IO.Path]::GetFileName($copy.To)), $false)
            $copied++
        }
        [IO.Directory]::Move($stage, $destinationPath)
        Write-Host "导出完成：$photos 张照片，源文件保持原位。" -ForegroundColor Green
    }
    catch {
        Write-Warning "导出没有完成。已复制的临时文件保留在：$stage；可检查后删除。"
        throw
    }
    finally { Write-Progress -Activity '复制精选照片' -Completed }
}
if ($PassThru) { [pscustomobject]@{ Photos = $photos; Planned = $copies.Count; Copied = $copied; Destination = $destinationPath; DryRun = [bool]$DryRun } }
