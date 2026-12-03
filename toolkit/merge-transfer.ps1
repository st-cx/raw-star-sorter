#requires -Version 5.1
# The entry point supplies the verified batch root and the names of its photo folders.
function Resolve-MergeDestination([string]$Value) {
    $candidate = [IO.Path]::GetFullPath([IO.Path]::Combine($root, $Value))
    $leaf = [IO.Path]::GetFileName($candidate.TrimEnd('\','/'))
    if (-not $leaf -or $leaf -match '^\.raw-star-' -or $leaf -in '.','..') { throw '请选择一个独立的新目标文件夹。' }
    $candidate = $candidate.TrimEnd('\','/')
    $parent = [IO.Path]::GetDirectoryName($candidate)
    if (-not $parent -or -not [IO.Directory]::Exists($parent)) { throw "目标的上一级文件夹不存在：$Value" }
    $full = Assert-LocalPath $parent $candidate
    if ($full -eq $root) { throw '请选择批次目录以外或批次内的新子文件夹。' }
    foreach ($name in $photoFolders + @('.raw-star-sorter')) {
        $reserved = [IO.Path]::Combine($root, $name)
        if ($full -eq $reserved -or $full.StartsWith($reserved + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw "目标不能放进来源或备份目录：$reserved"
        }
    }
    return $full
}
function Assert-MergeStamp([string]$Path, $Item) {
    $file = [IO.FileInfo]::new($Path)
    if (-not $file.Exists -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $file.Length -ne $Item.Length -or $file.LastWriteTimeUtc.Ticks -ne [long]$Item.Ticks) {
        throw "文件已变更、缺失或为链接：$Path"
    }
}
function New-MergeSubdirectory([string]$Base, [string]$Relative, [hashtable]$Created) {
    $sub = [IO.Path]::GetDirectoryName($Relative)
    if ($sub -and -not $Created.ContainsKey($sub)) {
        $folder = Assert-LocalPath $Base ([IO.Path]::Combine($Base,$sub))
        $null = [IO.Directory]::CreateDirectory($folder)
        $Created[$sub] = $true
    }
}
function Copy-MergeFiles($Items, [string]$OutputPath) {
    $null = Resolve-MergeDestination $OutputPath
    if (Test-Path -LiteralPath $OutputPath) { throw "目标已经存在：$OutputPath" }
    $parent = [IO.Path]::GetDirectoryName($OutputPath)
    $stage = Assert-LocalPath $parent ([IO.Path]::Combine($parent,'.raw-star-copy-' + [Guid]::NewGuid().ToString('N')))
    $null = [IO.Directory]::CreateDirectory($stage)
    $created = @{}
    $timer = [Diagnostics.Stopwatch]::StartNew()
    try {
        for ($i = 0; $i -lt $Items.Count; $i++) {
            $item = $Items[$i]
            New-MergeSubdirectory $stage $item.Relative $created
            $null = Assert-LocalPath $root $item.From
            Assert-MergeStamp $item.From $item
            [IO.File]::Copy($item.From, [IO.Path]::Combine($stage,$item.Relative), $false)
            Assert-MergeStamp $item.From $item
            if ($i -eq 0 -or $timer.ElapsedMilliseconds -ge 400) {
                Write-Progress -Activity '复制合并文件' -Status "$($i+1) / $($Items.Count)" -PercentComplete (100*($i+1)/$Items.Count)
                $timer.Restart()
            }
        }
        $null = Resolve-MergeDestination $OutputPath
        [IO.Directory]::Move($stage, $OutputPath)
    } catch { Write-Warning "复制未完成，临时副本位于 $stage"; throw }
    finally { Write-Progress -Activity '复制合并文件' -Completed }
}
function Save-MergeJournal($Journal, [string]$Path) {
    $temporary = $Path + '.' + $Journal.Id
    $stream = [IO.File]::Open($temporary, 'CreateNew', 'Write', 'None')
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $Journal -Depth 5 -Compress))
        $stream.Write($bytes,0,$bytes.Length)
        $stream.Flush($true)
    } finally { $stream.Dispose() }
    [IO.File]::Move($temporary, $Path)
}
function Read-MergeJournal([string]$Path) {
    $null = Assert-LocalPath $root $Path
    $journal = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($Path))
    $version = if ($StudioTransfer) { 2 } else { 1 }
    if ($journal.Version -ne $version -or $journal.Root -ne $root -or $journal.Id -notmatch '^[a-f0-9]{32}$' -or -not $journal.Items.Count) {
        throw "移动记录与批次不符，请检查：$Path"
    }
    return $journal
}
function Test-MergeMarker([string]$Directory, [string]$Token) {
    $path = Assert-LocalPath $Directory ([IO.Path]::Combine($Directory,$Token))
    return [IO.File]::Exists($path) -and [IO.File]::ReadAllText($path) -ceq $Token
}
function Remove-MergeWorkFile([string]$Directory, [string]$Path) {
    $null = Assert-LocalPath $Directory $Path
    $attributes = [IO.File]::GetAttributes($Path)
    if ($attributes -band [IO.FileAttributes]::ReadOnly) {
        [IO.File]::SetAttributes($Path, $attributes -band (-bnot [IO.FileAttributes]::ReadOnly))
    }
    [IO.File]::Delete($Path)
}
function Get-MergeTransaction($Journal) {
    $parents = @{}
    foreach ($dir in @('') + $photoFolders) { $parents[[IO.Path]::Combine($root,$dir)] = $true }
    $fromNames = @{}
    $toNames = @{}
    # Only the original direct photo folders and a known one-level rating layout can be replayed.
    foreach ($item in $Journal.Items) {
        $source = Assert-LocalPath $root $item.From
        $sub = [IO.Path]::GetDirectoryName($item.Relative)
        $invalid = if ($StudioTransfer) {
            -not (Test-StudioItem $source $item.Relative $Journal.Extensions)
        } else {
            -not $parents.ContainsKey([IO.Path]::GetDirectoryName($source)) -or
            [IO.Path]::GetExtension($source) -notin '.jpg','.jpeg','.nef','.xmp' -or
            ($sub -and $sub -notin '0','1','2','3','4','5','未评分','拒绝')
        }
        if ($invalid -or [IO.Path]::GetFileName($source) -cne [IO.Path]::GetFileName($item.Relative) -or
            $fromNames.ContainsKey($source) -or $toNames.ContainsKey($item.Relative)) { throw "移动记录包含无效或重复的路径：$source" }
        $fromNames[$source] = $true
        $toNames[$item.Relative] = $true
    }
    $output = Resolve-MergeDestination $Journal.Destination
    $parent = [IO.Path]::GetDirectoryName($output)
    $token = '.raw-star-merge-' + $Journal.Id
    [pscustomobject]@{
        Destination = $output; Token = $token
        Stage = Assert-LocalPath $parent ([IO.Path]::Combine($parent, $token))
        Holding = Assert-LocalPath $root ([IO.Path]::Combine($root, '.raw-star-sorter', 'merge-hold-' + $Journal.Id))
        CrossVolume = [IO.Path]::GetPathRoot($root) -ne [IO.Path]::GetPathRoot($output)
    }
}
function Restore-UnpublishedMerge($Journal) {
    $tx = Get-MergeTransaction $Journal
    if ([IO.Directory]::Exists($tx.Destination) -and (Test-MergeMarker $tx.Destination $tx.Token)) {
        throw '目标已经发布，请选择 Y 完成核验。'
    }
    $hasStage = [IO.Directory]::Exists($tx.Stage)
    if ($hasStage -and -not (Test-MergeMarker $tx.Stage $tx.Token) -and [IO.Directory]::GetFileSystemEntries($tx.Stage).Length) {
        throw "暂存目录无法识别：$($tx.Stage)"
    }
    $moves = [Collections.Generic.List[object]]::new()
    for ($i = 0; $i -lt $Journal.Items.Count; $i++) {
        $item = $Journal.Items[$i]
        $saved = if ($tx.CrossVolume) { Assert-LocalPath $tx.Holding ([IO.Path]::Combine($tx.Holding,[string]$i)) }
            else { Assert-LocalPath $tx.Stage ([IO.Path]::Combine($tx.Stage,$item.Relative)) }
        if (-not [IO.File]::Exists($saved)) { continue }
        if (Test-Path -LiteralPath $item.From) { throw "原位置已被占用，请先处理：$($item.From)" }
        Assert-MergeStamp $saved $item
        $moves.Add([pscustomobject]@{ From = $saved; To = $item.From })
    }
    foreach ($move in $moves) {
        $null = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($move.To))
        [IO.File]::Move($move.From,$move.To)
    }
    if ([IO.Directory]::Exists($tx.Holding)) { [IO.Directory]::Delete($tx.Holding,$false) }
    [IO.File]::Delete($pendingFile)
    if ($hasStage) {
        if (Test-MergeMarker $tx.Stage $tx.Token) { [IO.File]::Delete([IO.Path]::Combine($tx.Stage,$tx.Token)) }
        foreach ($dir in [IO.Directory]::GetDirectories($tx.Stage)) {
            $null = Assert-LocalPath $tx.Stage $dir
            if (-not [IO.Directory]::GetFileSystemEntries($dir).Length) { [IO.Directory]::Delete($dir,$false) }
        }
        if (-not [IO.Directory]::GetFileSystemEntries($tx.Stage).Length) { [IO.Directory]::Delete($tx.Stage,$false) }
        else { Write-Host "原文件已还原，暂存副本可在此检查：$($tx.Stage)" }
    }
    Write-Host "已撤回未发布的合并，放回 $($moves.Count) 个文件。"
}
function Complete-MergeMove($Journal) {
    $tx = Get-MergeTransaction $Journal
    $output = $tx.Destination
    $stage = $tx.Stage
    $holding = $tx.Holding
    $token = $tx.Token
    $crossVolume = $tx.CrossVolume
    $files = $Journal.Items
    $created = @{}
    $timer = [Diagnostics.Stopwatch]::StartNew()
    try {
        $published = Test-Path -LiteralPath $output
        if ($published -and -not (Test-MergeMarker $output $token)) { throw "目标已被其他文件占用：$output" }
        if ($published -and -not $crossVolume) {
            foreach ($item in $files) {
                $final = Assert-LocalPath $output ([IO.Path]::Combine($output,$item.Relative))
                Assert-MergeStamp $final $item
            }
        }
        if (-not $published) {
            if (-not [IO.Directory]::Exists($stage)) { $null = [IO.Directory]::CreateDirectory($stage) }
            if (-not (Test-MergeMarker $stage $token)) {
                if ([IO.Directory]::GetFileSystemEntries($stage).Length) { throw "暂存目录无法识别：$stage" }
                [IO.File]::WriteAllText([IO.Path]::Combine($stage,$token),$token)
            }
            if ($crossVolume) { $null = [IO.Directory]::CreateDirectory($holding) }
            for ($i = 0; $i -lt $files.Count; $i++) {
                $item = $files[$i]
                New-MergeSubdirectory $stage $item.Relative $created
                $to = Assert-LocalPath $stage ([IO.Path]::Combine($stage,$item.Relative))
                $source = $item.From
                if ($crossVolume) {
                    # Keep the original on its own volume until the published copy has been hashed.
                    $kept = Assert-LocalPath $holding ([IO.Path]::Combine($holding,[string]$i))
                    if ([IO.File]::Exists($kept)) {
                        if (Test-Path -LiteralPath $source) { throw "原位置又出现了文件：$source" }
                    } else {
                        Assert-MergeStamp $source $item
                        [IO.File]::Move($source,$kept)
                    }
                    Assert-MergeStamp $kept $item
                    if (-not [IO.File]::Exists($to)) {
                        $part = $to + '.part'
                        if ([IO.File]::Exists($part)) { Remove-MergeWorkFile $stage $part }
                        [IO.File]::Copy($kept,$part,$false)
                        [IO.File]::Move($part,$to)
                    }
                } elseif ([IO.File]::Exists($to)) {
                    if (Test-Path -LiteralPath $source) { throw "原位置和暂存位置均有文件：$source" }
                    Assert-MergeStamp $to $item
                } else {
                    Assert-MergeStamp $source $item
                    [IO.File]::Move($source,$to)
                }
                if ($i -eq 0 -or $timer.ElapsedMilliseconds -ge 400) {
                    Write-Progress -Activity '移动合并文件' -Status "$($i+1) / $($files.Count)" -PercentComplete (100*($i+1)/$files.Count)
                    $timer.Restart()
                }
            }
            $null = Resolve-MergeDestination $output
            [IO.Directory]::Move($stage,$output)
        }
        if ($crossVolume) {
            Write-Host '正在逐个校验跨盘副本的 SHA-256，并释放已核实的源盘文件。'
            $hash = [Security.Cryptography.SHA256]::Create()
            try {
                for ($i = 0; $i -lt $files.Count; $i++) {
                    $kept = Assert-LocalPath $holding ([IO.Path]::Combine($holding,[string]$i))
                    $final = Assert-LocalPath $output ([IO.Path]::Combine($output,$files[$i].Relative))
                    if (-not [IO.File]::Exists($final)) { throw "缺少已合并文件：$final" }
                    if (-not [IO.File]::Exists($kept)) { continue }
                    # Keep the destination open without write or delete sharing until the original is released.
                    $stream = [IO.File]::Open($final,'Open','Read','Read')
                    $original = $null
                    try {
                        $original = [IO.File]::Open($kept, 'Open', 'Read', ([IO.FileShare]::Read -bor [IO.FileShare]::Delete))
                        $finalHash = [Convert]::ToBase64String($hash.ComputeHash($stream))
                        $sourceHash = [Convert]::ToBase64String($hash.ComputeHash($original))
                        if ($sourceHash -cne $finalHash) { throw "跨盘副本校验失败，源文件保留在 $kept，请检查 $final" }
                        Remove-MergeWorkFile $holding $kept
                    } finally { if ($original) { $original.Dispose() }; $stream.Dispose() }
                    if ($i -eq 0 -or $timer.ElapsedMilliseconds -ge 400) {
                        Write-Progress -Activity '移动合并文件' -Status "跨盘校验 $($i+1) / $($files.Count)" -PercentComplete (100*($i+1)/$files.Count)
                        $timer.Restart()
                    }
                }
            } finally { $hash.Dispose() }
            if ([IO.Directory]::Exists($holding)) { [IO.Directory]::Delete($holding,$false) }
        }
        [IO.File]::Delete($pendingFile)
        try { [IO.File]::Delete([IO.Path]::Combine($output,$token)) }
        catch { Write-Warning "移动已完成，目标中仍有本次进度标记：$token" }
    } catch {
        Write-Warning "移动进度保存在 $pendingFile。处理提示后，回到同一批次的「3 合并与导出」，重新进入合并即可继续。"
        throw
    } finally { Write-Progress -Activity '移动合并文件' -Completed }
}
