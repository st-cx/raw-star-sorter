#requires -Version 5.1
# Used only when the joint workflow forces the rating and preserves missing source tags.
function Get-MatchingSyncTargets($Pairs, [hashtable]$RatingOverrides, [string]$Tool) {
    $matching = [hashtable]::new([StringComparer]::OrdinalIgnoreCase)
    if (-not $Pairs.Count -or -not $RatingOverrides.Count) { return $matching }
    $reads = [Collections.Generic.List[object]]::new()
    try {
        $paths = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
        $jpgPaths = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
        foreach ($pair in $Pairs) {
            if (-not $RatingOverrides.ContainsKey([IO.Path]::GetFileNameWithoutExtension($pair.Jpg))) { continue }
            $jpg = [IO.Path]::GetFullPath($pair.Jpg)
            $null = $jpgPaths.Add($jpg)
            $null = $paths.Add($jpg)
            $null = $paths.Add([IO.Path]::GetFullPath($pair.Raw))
            if ($pair.Sidecar) { $null = $paths.Add([IO.Path]::GetFullPath($pair.Sidecar)) }
        }
        $before = [hashtable]::new([StringComparer]::OrdinalIgnoreCase)
        $jpgFiles = [Collections.Generic.List[string]]::new()
        $targetFiles = [Collections.Generic.List[string]]::new()
        foreach ($path in $paths) {
            $info = [IO.FileInfo]::new($path)
            if (-not $info.Exists -or ($info.Attributes -band [IO.FileAttributes]::ReparsePoint)) { continue }
            $before.Add($path, $info)
            if ($jpgPaths.Contains($path)) { $jpgFiles.Add($path) } else { $targetFiles.Add($path) }
        }
        $fileCount = $before.Count
        if (-not $jpgFiles.Count -or -not $targetFiles.Count) { return $matching }
        if ($fileCount -lt 400) { $jpgFiles.AddRange($targetFiles); $targetFiles.Clear() }
        Write-Host "正在只读核对 $fileCount 个文件的现有标签。"
        # Group family 4 exposes duplicate tags. The wildcards include language alternatives.
        $options = [string[]]@('-charset', 'filename=UTF8', '-j', '-G1:4', '-a', '-n', '-struct', '-q',
            '-FileType', '-Warning', '-Error', '-IFD0:Rating', '-XMP:Rating', '-XMP:RatingPercent',
            '-XMP:Label', '-XMP:Subject', '-XMP:HierarchicalSubject', '-XMP:Description*',
            '-XMP:Title*', '-XMP:Creator', '-XMP:Rights*', '-IPTC:Keywords')
        $start = [Diagnostics.ProcessStartInfo]::new()
        $start.FileName = $Tool
        $start.UseShellExecute = $false
        $start.CreateNoWindow = $true
        $start.RedirectStandardOutput = $true
        $start.RedirectStandardError = $true
        $start.StandardOutputEncoding = [Text.Encoding]::UTF8
        $start.StandardErrorEncoding = [Text.Encoding]::UTF8
        $start.EnvironmentVariables['LC_ALL'] = 'C'
        $watch = [Diagnostics.Stopwatch]::StartNew()
        foreach ($files in @($jpgFiles, $targetFiles)) {
            if (-not $files.Count) { continue }
            $files.Sort([StringComparer]::OrdinalIgnoreCase)
            $read = [pscustomobject]@{ ArgumentFile = [IO.Path]::GetTempFileName(); Process = $null; Stdout = $null; Stderr = $null; Json = $null }
            $reads.Add($read)
            [IO.File]::WriteAllLines($read.ArgumentFile, ($options + $files.ToArray()), [Text.UTF8Encoding]::new($false))
            $start.Arguments = '-@ "' + $read.ArgumentFile + '"'
            $read.Process = [Diagnostics.Process]::Start($start)
            $read.Stdout = $read.Process.StandardOutput.ReadToEndAsync()
            $read.Stderr = $read.Process.StandardError.ReadToEndAsync()
        }
        $readFailed = $false
        foreach ($read in $reads) {
            while (-not $read.Process.WaitForExit(1500)) {
                Write-Progress -Id 21 -Activity '核对现有标签' -Status ("ExifTool 正在读取 $fileCount 个文件，已用 {0:N0} 秒" -f $watch.Elapsed.TotalSeconds)
            }
            $read.Json = $read.Stdout.GetAwaiter().GetResult()
            $messages = $read.Stderr.GetAwaiter().GetResult()
            if ($read.Process.ExitCode -ne 0 -or $messages.Trim()) { $readFailed = $true }
        }
        if ($readFailed) { throw 'ExifTool 未能无警告地完成读取。' }
        $rows = [hashtable]::new([StringComparer]::OrdinalIgnoreCase)
        foreach ($read in $reads) {
            $entries = ConvertFrom-Json -InputObject $read.Json -ErrorAction Stop
            foreach ($entry in $entries) {
                $path = [IO.Path]::GetFullPath([string]$entry.SourceFile)
                if (-not $before.ContainsKey($path) -or $rows.ContainsKey($path)) { throw 'ExifTool 返回了未知或重复的文件路径。' }
                $rows[$path] = $null
                $current = [IO.FileInfo]::new($path)
                $original = $before[$path]
                if ($current.Exists -and -not ($current.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
                    $current.Length -eq $original.Length -and $current.LastWriteTimeUtc -eq $original.LastWriteTimeUtc) { $rows[$path] = $entry }
            }
        }
        $percentByRating = @(0, 1, 25, 50, 75, 99)
        foreach ($pair in $Pairs) {
            $base = [IO.Path]::GetFileNameWithoutExtension($pair.Jpg)
            if (-not $RatingOverrides.ContainsKey($base)) { continue }
            $rating = [string]$RatingOverrides[$base]
            $source = $rows[$pair.Jpg]
            # Exactly SourceFile, FileType and the canonical XMP rating. Everything else uses the writer.
            if ($rating -notmatch '^[0-5]$' -or $null -eq $source -or @($source.PSObject.Properties).Count -ne 3 -or
                $source.'File:FileType' -cne 'JPEG' -or $source.'XMP-xmp:Rating' -isnot [ValueType] -or
                [string]$source.'XMP-xmp:Rating' -cne $rating) { continue }
            foreach ($target in @($pair.Raw, $pair.Sidecar)) {
                if (-not $target) { continue }
                $row = $rows[$target]
                if ($null -eq $row -or @($row.PSObject.Properties).Count -ne 4) { continue }
                if ($target -eq $pair.Sidecar) {
                    if ($row.'File:FileType' -cne 'XMP') { continue }
                }
                elseif ($row.'File:FileType' -cnotin @('NEF', 'NRW', 'TIFF')) { continue }
                if ($row.'XMP-xmp:Rating' -is [ValueType] -and $row.'XMP-microsoft:RatingPercent' -is [ValueType] -and
                    [string]$row.'XMP-xmp:Rating' -ceq $rating -and
                    [string]$row.'XMP-microsoft:RatingPercent' -ceq [string]$percentByRating[[int]$rating]) {
                    $matching[$target] = $true
                }
            }
        }
    }
    catch [Management.Automation.PipelineStoppedException] { throw }
    catch {
        $matching.Clear()
        Write-Warning "未能确认现有标签，相关目标列为需要常规同步。$($_.Exception.Message)"
    }
    finally {
        foreach ($read in $reads) {
            try {
                if ($read.Process -and -not $read.Process.HasExited) {
                    # Drain an already-started reader if starting/parsing the other reader failed.
                    if (-not $read.Stdout) { $read.Stdout = $read.Process.StandardOutput.ReadToEndAsync() }
                    if (-not $read.Stderr) { $read.Stderr = $read.Process.StandardError.ReadToEndAsync() }
                    $read.Process.WaitForExit()
                }
                if ($read.Stdout) { $null = $read.Stdout.GetAwaiter().GetResult() }
                if ($read.Stderr) { $null = $read.Stderr.GetAwaiter().GetResult() }
            }
            catch { Write-Verbose "结束标签核对进程时收到消息：$($_.Exception.Message)" }
            finally {
                if ($read.Process) { $read.Process.Dispose() }
                try { [IO.File]::Delete($read.ArgumentFile) }
                catch { Write-Warning "临时参数文件未能移除：$($read.ArgumentFile)" }
            }
        }
        Write-Progress -Id 21 -Activity '核对现有标签' -Completed
    }
    return $matching
}
