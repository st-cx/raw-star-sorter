#requires -Version 5.1
[CmdletBinding()]
param([string]$Path = '', [string]$ExifToolPath = '')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'workflow-common.ps1')
function Select-PhotoFolder {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialog.Description = '选择照片批次根目录（包含 matched_jpg 和 RAW 的目录）'
    try { if ($dialog.ShowDialog() -eq 'OK') { return $dialog.SelectedPath } }
    finally { $dialog.Dispose() }
    return ''
}
function Confirm-Action([string]$Message) { return (Read-Host "$Message 输入 Y 执行，回车取消") -match '^(y|yes|是)$' }
if (-not $Path) { $Path = Select-PhotoFolder }
if (-not $Path) { return }
$Path = (Get-Item -LiteralPath $Path.Trim('"')).FullName
if (-not [IO.Directory]::Exists($Path)) { throw '请选择照片文件夹。' }
$unratedAction = 'Skip'
$ratingSession = @{}
try {
    while ($true) {
        Write-Host "`nRAW 星级归档工具 · 照片：$Path" -ForegroundColor Cyan
        Write-Host "未打星的 JPG 当前按「$(if ($unratedAction -eq 'Skip') { '跳过' } else { '归入 0 星' })」处理。已保存 0 星的归入 0。"
        Write-Host @'
1  首次匹配同名 NEF、JPG 和 XMP，分到 matched 文件夹
2  只看 JPG 星级和预计移动数量
3  按 JPG 星级移动 RAW 和已有 XMP 到 0～5 文件夹
4  按星级归类，再核对并同步 RAW 和已有 XMP 的星级、标签
5  导出所有 JPG 的归类计划 CSV
6  撤销上次星级归类，还原 RAW 和 XMP 的位置
7  按最低星级复制精选照片到新文件夹
8  切换未打星 JPG 的处理方式
9  更换照片目录
10 合并所选 1～5 星文件夹到一个目录
11 按所选星级合并同名 JPG 和 NEF，可平铺或分星级
B  收纳照片旁的 _original 备份
C  只读核对已归类照片的同步状态
H  查看操作说明                         0  退出
'@
        $choice = Read-Host '请选择'
        if ($choice -eq '0') { return }
        $options = @{ Path = $Path; ExifToolPath = $ExifToolPath; UnratedAction = $unratedAction; RatingSession = $ratingSession }
        try {
            switch ($choice) {
                '1' { & (Join-Path $PSScriptRoot 'photo-sort.ps1') -Path $Path -Review }
                '2' { & (Join-Path $PSScriptRoot 'sort-by-rating.ps1') @options -DryRun }
                { $_ -in '3', '4' } {
                    & (Join-Path $PSScriptRoot 'sort-by-rating.ps1') @options -Review -SyncTags:($choice -eq '4')
                }
                '5' {
                    $report = Join-Path $Path ('星级归类清单-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.csv')
                    & (Join-Path $PSScriptRoot 'sort-by-rating.ps1') @options -DryRun -ReportPath $report
                }
                '6' {
                    & (Join-Path $PSScriptRoot 'undo-last-sort.ps1') -Path $Path -DryRun
                    if (Confirm-Action '撤销上次星级归类。') { & (Join-Path $PSScriptRoot 'undo-last-sort.ps1') -Path $Path }
                }
                '7' {
                    $minimum = Read-Host '最低星级 0-5（回车为 4）'
                    if (-not $minimum) { $minimum = '4' }
                    if ($minimum -notmatch '^[0-5]$') { throw '请输入 0-5。' }
                    $format = Read-Host '复制格式 J=JPG、R=RAW+XMP、B=两者（回车为 B）'
                    $formatName = switch ($format.ToUpperInvariant()) { 'J' { 'Jpg' }; 'R' { 'Raw' }; '' { 'Both' }; 'B' { 'Both' }; default { throw '请输入 J、R 或 B。' } }
                    $destination = (Read-Host '输入新的导出文件夹完整路径').Trim('"')
                    $exportOptions = @{ Path = $Path; ExifToolPath = $ExifToolPath; Destination = $destination; MinRating = [int]$minimum; Format = $formatName; RatingSession = $ratingSession }
                    & (Join-Path $PSScriptRoot 'export-selected.ps1') @exportOptions -Review
                }
                '8' { $unratedAction = if ($unratedAction -eq 'Skip') { 'Zero' } else { 'Skip' } }
                '9' {
                    $selected = Select-PhotoFolder
                    if ($selected) { Reset-PhotoRatingSession $ratingSession; $Path = $selected }
                }
                { $_ -in '10','11' } {
                    $mode = if ($choice -eq '10') { 'StarFolders' } else { 'Pairs' }
                    & (Join-Path $PSScriptRoot 'merge-photos.ps1') -Path $Path -Mode $mode -Interactive -ExifToolPath $ExifToolPath -RatingSession $ratingSession
                }
                'B' {
                    $preview = & (Join-Path $PSScriptRoot 'organize-backups.ps1') -Path $Path -DryRun -PassThru
                    if ($preview.Planned -and (Confirm-Action '将备份集中收纳，照片内容不变；这不会释放磁盘空间。')) {
                        & (Join-Path $PSScriptRoot 'organize-backups.ps1') -Path $Path
                    }
                }
                'C' {
                    $plan = & (Join-Path $PSScriptRoot 'sort-by-rating.ps1') @options -PlanOnly
                    $ratings = @{}
                    foreach ($item in $plan.Items) {
                        if ($item.Status -eq 'AlreadySorted') { $ratings[$item.BaseName] = $item.Rating }
                    }
                    if ($plan.Groups.Count) { Write-Host "另有 $($plan.Groups.Count) 组待归类。选 4 可归类后同步。" }
                    if ($ratings.Count) {
                        $check = & (Join-Path $PSScriptRoot 'sync-tags-to-nef.ps1') -Path $Path -ExifToolPath $ExifToolPath -CentralBackup -KeepMissingTags -RatingOverrides $ratings -CheckSync -PassThru
                        if ($check.BlockedTargets) {
                            $blocked = @($check.TargetResults | Where-Object { $_.RawStatus -eq 'Blocked' -or $_.SidecarStatus -eq 'Blocked' })
                            foreach ($row in ($blocked | Select-Object -First 20)) {
                                Write-Warning ("{0}  {1}" -f [IO.Path]::GetFileName($row.Jpg),$row.Detail)
                            }
                            if ($blocked.Count -gt 20) { Write-Host "共有 $($blocked.Count) 组受阻，这里列出前 20 组。" }
                        }
                    } else { Write-Host '当前没有已归类且符合评分策略的照片可核对。' }
                }
                { $_ -in 'H', '?' } {
                    Write-Host @'
第一次使用，选 1 将同名 NEF 和 JPG 配成对。打开 matched_jpg 给 JPG 打星，再把元数据保存到 JPG。
只想把原片分到星级文件夹，直接选 3。想在 RAW 中也看到星级、颜色和关键字，直接选 4。
3 和 4 都自带预览。核对数量后输入 Y 执行，按回车取消。同一菜单会复用星级，检测到 JPG 变化时重新读取。
4 会先核对星级。纯评分照片已一致的目标会跳过，需要写入的文件先集中备份。只读文件或已有 ExifTool 临时文件会提示受阻。
C 可只读核对已归类的照片，显示已一致、待写和受阻的数量。
10 把指定星级目录里的 JPG、NEF、XMP 放进一个新目录，可以选 1-5、2-4 或 1,3,5。
11 先选星级，回车为 1-5 星，0 星留在原位。可填 4,5 或 2-4，A 表示全部配对（含 0 星）。
再选 1 把选中的 JPG、NEF 和 XMP 全部放一起，或选 2 按星级分目录。
10 和 11 每次都可选 C 复制或 M 移动。回车默认复制。移动会移走原文件，预览后输入 Y 执行。
首次备份的速度取决于原片总大小。6 只还原星级归类移动的位置。要复制四、五星成片可选 7。
完整的星级规则、独立 BAT 编号及 PowerShell 参数见工具目录里的 README.md。
'@
                }
                default { Write-Host '请输入 0～11、B、C 或 H。' }
            }
        }
        catch { Write-Host "操作未完成：$($_.Exception.Message)" -ForegroundColor Red }
    }
}
finally { Reset-PhotoRatingSession $ratingSession }
