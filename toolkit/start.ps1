#requires -Version 5.1
[CmdletBinding()]
param([string]$Path = '', [string]$ExifToolPath = '')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'workflow-common.ps1')

function Select-PhotoFolder {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialog.Description = '选择整批照片所在的文件夹'
    try { if ($dialog.ShowDialog() -eq 'OK') { return $dialog.SelectedPath } }
    finally { $dialog.Dispose() }
}

function Read-MenuChoice([string]$Prompt, [string[]]$Choices) {
    while ($true) {
        $reply = Read-Host $Prompt
        if ([string]::IsNullOrWhiteSpace($reply)) { return '0' }
        $reply = $reply.Trim()
        if ($reply -in $Choices) { return $reply }
        Write-Host ("可选输入为 " + ($Choices -join '、'))
    }
}

function Confirm-Action([string]$Message) {
    return (Read-Host "$Message 输入 Y 执行，回车取消") -match '^(y|yes|是)$'
}

function Show-SyncStatus([hashtable]$Batch) {
    $plan = & (Join-Path $PSScriptRoot 'sort-by-rating.ps1') @Batch -PlanOnly
    if ($plan.RawOnly) {
        Write-Host '当前没有已配对的 JPG 可核对。选择「2 按星级整理」可查看 NEF 的评分。'
        return
    }
    $ratings = @{}
    foreach ($item in $plan.Items) {
        if ($item.Jpg -and $item.Status -eq 'AlreadySorted') { $ratings[$item.BaseName] = $item.Rating }
    }
    if ($plan.Groups.Count) { Write-Host "另有 $($plan.Groups.Count) 组待整理。回到主菜单选 2，可预览后归类。" }
    if (-not $ratings.Count) {
        Write-Host '当前没有已归类且符合评分策略的配对可核对。'
        return
    }
    $check = & (Join-Path $PSScriptRoot 'sync-tags-to-nef.ps1') -Path $Batch.Path -ExifToolPath $Batch.ExifToolPath -CentralBackup -KeepMissingTags -RatingOverrides $ratings -CheckSync -PassThru
    if ($check.BlockedTargets) {
        $blocked = @($check.TargetResults | Where-Object { $_.RawStatus -eq 'Blocked' -or $_.SidecarStatus -eq 'Blocked' })
        foreach ($row in ($blocked | Select-Object -First 20)) {
            Write-Warning ("{0}  {1}" -f [IO.Path]::GetFileName($row.Jpg), $row.Detail)
        }
        if ($blocked.Count -gt 20) { Write-Host "共有 $($blocked.Count) 组受阻，这里列出前 20 组。" }
    }
}

function Invoke-DeliveryMenu([hashtable]$Batch) {
    Write-Host '合并与导出' -ForegroundColor Cyan
    Write-Host @'
1  合并星级文件夹里的照片到一个目录
2  按星级合并同名 JPG 和 NEF，可全部放一起或分星级
3  按最低星级复制精选，可只选 JPG 或 NEF
0  返回主菜单
'@
    $choice = Read-MenuChoice '选择交付方式' @('1','2','3','0')
    if ($choice -eq '0') { return }
    $options = @{ Path = $Batch.Path; ExifToolPath = $Batch.ExifToolPath; RatingSession = $Batch.RatingSession }
    if ($choice -in '1','2') {
        $mode = if ($choice -eq '1') { 'StarFolders' } else { 'Pairs' }
        & (Join-Path $PSScriptRoot 'merge-photos.ps1') @options -Mode $mode -Interactive
        return
    }
    $minimum = Read-Host '最低星级 0-5（回车为 4）'
    if (-not $minimum) { $minimum = '4' }
    if ($minimum -notmatch '^[0-5]$') { throw '请输入 0-5。' }
    $format = Read-Host '复制格式 J=JPG、R=NEF 和已有 XMP、B=两者（回车为 B）'
    $formatName = switch ($format) {
        'J' { 'Jpg' }
        'R' { 'Raw' }
        { $_ -in '', 'B' } { 'Both' }
        default { throw '请输入 J、R 或 B。' }
    }
    $destination = ([string](Read-Host '新导出文件夹的完整路径（回车返回主菜单）')).Trim().Trim('"')
    if ($destination) {
        & (Join-Path $PSScriptRoot 'export-selected.ps1') @options -Destination $destination -MinRating ([int]$minimum) -Format $formatName -Review
    }
}

function Invoke-ToolsMenu([hashtable]$Batch) {
    $policy = if ($Batch.UnratedAction -eq 'Skip') { '留在原处' } else { '归入 0 星' }
    Write-Host '工具与设置' -ForegroundColor Cyan
    Write-Host @"
1  撤销上次按星级移动
2  只读核对已归类照片的 JPG 标签同步状态
3  收纳照片旁的 _original 备份
4  未评分照片的处理方式（当前为$policy）
5  更换照片目录
H  使用说明
0  返回主菜单
"@
    switch (Read-MenuChoice '选择工具' @('1','2','3','4','5','H','0')) {
        '1' {
            & (Join-Path $PSScriptRoot 'undo-last-sort.ps1') -Path $Batch.Path -DryRun
            if (Confirm-Action '还原上次按星级移动的文件位置。') {
                & (Join-Path $PSScriptRoot 'undo-last-sort.ps1') -Path $Batch.Path
            }
        }
        '2' { Show-SyncStatus $Batch }
        '3' {
            $preview = & (Join-Path $PSScriptRoot 'organize-backups.ps1') -Path $Batch.Path -DryRun -PassThru
            if ($preview.Planned -and (Confirm-Action '将原位备份集中收纳到本批次的备份目录。')) {
                & (Join-Path $PSScriptRoot 'organize-backups.ps1') -Path $Batch.Path
            }
        }
        '4' {
            Write-Host '仅影响没有保存评分的照片。明确的 0 星始终归入 0，拒绝标记跳过。'
            $setting = Read-MenuChoice '1 留在原处，2 归入 0 星，0 返回' @('1','2','0')
            if ($setting -eq '1') { $Batch.UnratedAction = 'Skip'; Write-Host '未评分照片将留在原处。' }
            if ($setting -eq '2') { $Batch.UnratedAction = 'Zero'; Write-Host '未评分照片将归入 0 星。' }
        }
        '5' {
            $selected = Select-PhotoFolder
            if ($selected) { Reset-PhotoRatingSession $Batch.RatingSession; $Batch.Path = $selected }
        }
        'H' {
            Write-Host @'
JPG 和 NEF 混在一起时，先选 1 配对，在 matched_jpg 给 JPG 打星并保存到文件。
只有 NEF 时，直接给 NEF 打星并保存，再选 2。混拍时，未配对的 NEF 也按自身评分整理。
选 2 先看预览。Y 移动原片和已有 XMP，S 可额外同步配对 JPG 的星级和标签，C 保存完整清单。
选 3 合并或导出。两种合并都可选复制或移动。合并同名配对默认只选 1–5 星，0 星留在原处。
需要还原星级移动时选 T → 1。标签写入前的原文件在本批次 .raw-star-sorter 的备份目录中。
'@
        }
    }
}

if (-not $Path) { $Path = Select-PhotoFolder }
if (-not $Path) { return }
$folder = Get-Item -LiteralPath $Path.Trim('"')
if (-not $folder.PSIsContainer -or $folder.PSProvider.Name -ne 'FileSystem') { throw '请选择照片文件夹。' }
$batch = @{ Path = $folder.FullName; ExifToolPath = $ExifToolPath; UnratedAction = 'Skip'; RatingSession = @{} }
try {
    while ($true) {
        Write-Host ''
        Write-Host "选片工具  $($batch.Path)" -ForegroundColor Cyan
        Write-Host @'
1  准备评级     配对同名 JPG 和 NEF，只拍 NEF 可跳过
2  按星级整理   预览并移动已评级的 NEF，含未配对原片
3  合并与导出   合并星级文件夹、收集同名配对或复制精选

T  工具与设置   撤销、核对、更换目录         0  退出
'@
        try {
            switch (Read-MenuChoice '请选择' @('1','2','3','T','0')) {
                '0' { return }
                '1' {
                    $match = & (Join-Path $PSScriptRoot 'photo-sort.ps1') -Path $batch.Path -Review -PassThru
                    if ($match) { Write-Host '配对照片在 matched_jpg 给 JPG 打星，单独 NEF 直接打星。保存评级后回到这里选 2。' }
                }
                '2' { & (Join-Path $PSScriptRoot 'sort-by-rating.ps1') @batch -Interactive }
                '3' { Invoke-DeliveryMenu $batch }
                'T' { Invoke-ToolsMenu $batch }
            }
        }
        catch { Write-Host "操作未完成：$($_.Exception.Message)" -ForegroundColor Red }
    }
}
finally { Reset-PhotoRatingSession $batch.RatingSession }
