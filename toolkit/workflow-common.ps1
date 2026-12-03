#requires -Version 5.1
# Shared filesystem boundaries and append-only move history. No photo writes at import.
function Assert-LocalPath([string]$Root, [string]$Candidate) {
    $rootPath = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/')
    $full = [IO.Path]::GetFullPath($Candidate)
    if ($full -ne $rootPath -and -not $full.StartsWith($rootPath + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw "路径超出照片目录：$Candidate"
    }
    $cursor = $full
    while ($cursor) {
        # Read the entry itself, including dangling links. A planned target may not exist yet.
        try { $attributes = [IO.File]::GetAttributes($cursor) }
        catch [IO.FileNotFoundException] { $attributes = 0 }
        catch [IO.DirectoryNotFoundException] { $attributes = 0 }
        if ($attributes -band [IO.FileAttributes]::ReparsePoint) { throw "请使用真实文件夹，不能通过链接处理照片：$cursor" }
        $cursor = [IO.Path]::GetDirectoryName($cursor)
    }
    return $full
}
function Start-PhotoReview([string]$Root, [string[]]$Directories = @(), [string]$IgnoreFile = '') {
    $rootPath = Assert-LocalPath $Root $Root
    $paths = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    $null = $paths.Add($rootPath)
    foreach ($dir in $Directories) {
        $candidate = [IO.Path]::Combine($rootPath, $dir)
        $null = $paths.Add((Assert-LocalPath $rootPath $candidate))
    }
    if ($IgnoreFile) { $IgnoreFile = [IO.Path]::GetFullPath($IgnoreFile) }
    if (-not ('RawStarSorter.PreviewGuard' -as [type])) {
        # FileSystemWatcher callbacks must run without a PowerShell runspace.
        Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;

namespace RawStarSorter {
    public sealed class PreviewGuard : IDisposable {
        public readonly string Root;
        public readonly string[] Directories;
        private readonly HashSet<string> scope;
        private readonly string ignored;
        private readonly FileSystemWatcher watcher;
        private readonly Dictionary<string, string> original;
        private int changed;
        public bool HasNotifications { get { return watcher != null; } }

        public PreviewGuard(string root, string[] directories, string ignoreFile) {
            Root = root;
            Directories = directories;
            scope = new HashSet<string>(directories, StringComparer.OrdinalIgnoreCase);
            ignored = ignoreFile;
            try {
                watcher = new FileSystemWatcher(root);
                watcher.IncludeSubdirectories = true;
                watcher.NotifyFilter = NotifyFilters.FileName | NotifyFilters.DirectoryName |
                    NotifyFilters.LastWrite | NotifyFilters.Size | NotifyFilters.Attributes | NotifyFilters.CreationTime;
                watcher.Changed += OnChange;
                watcher.Created += OnChange;
                watcher.Deleted += OnChange;
                watcher.Renamed += delegate(object sender, RenamedEventArgs e) { Mark(e.OldFullPath); Mark(e.FullPath); };
                watcher.Error += delegate { Interlocked.Exchange(ref changed, 1); };
                watcher.EnableRaisingEvents = true;
            } catch (Exception error) {
                if (watcher != null) watcher.Dispose();
                if (!(error is IOException || error is UnauthorizedAccessException || error is NotSupportedException ||
                    error is System.ComponentModel.Win32Exception)) throw;
                // The operation verifies its rating sources or duplicate candidates on shares without notifications.
                watcher = null;
            }
            try { original = Snapshot(); }
            catch { Dispose(); throw; }
        }
        private void OnChange(object sender, FileSystemEventArgs e) { Mark(e.FullPath); }
        private void Mark(string path) {
            if (!String.Equals(path, ignored, StringComparison.OrdinalIgnoreCase) &&
                (scope.Contains(path) || scope.Contains(Path.GetDirectoryName(path))))
                Interlocked.Exchange(ref changed, 1);
        }
        private Dictionary<string, string> Snapshot() {
            var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (string path in Directories) {
                var directory = new DirectoryInfo(path);
                if (!directory.Exists) continue;
                if ((directory.Attributes & FileAttributes.ReparsePoint) != 0)
                    throw new IOException("预览目录变成了链接：" + path);
                foreach (FileSystemInfo entry in directory.EnumerateFileSystemInfos()) {
                    if (String.Equals(entry.FullName, ignored, StringComparison.OrdinalIgnoreCase)) continue;
                    var file = entry as FileInfo;
                    string stamp = ((int)entry.Attributes).ToString();
                    if (file != null) {
                        stamp += "/" + file.Length + "/" + file.LastWriteTimeUtc.Ticks + "/" + file.CreationTimeUtc.Ticks;
                    }
                    result[entry.FullName] = stamp;
                }
            }
            return result;
        }
        public bool IsCurrent() {
            if (Interlocked.CompareExchange(ref changed, 0, 0) != 0) return false;
            var current = Snapshot();
            if (current.Count != original.Count) return false;
            foreach (var pair in original) {
                string value;
                if (!current.TryGetValue(pair.Key, out value) || value != pair.Value) return false;
            }
            return Interlocked.CompareExchange(ref changed, 0, 0) == 0;
        }
        public void Dispose() { if (watcher != null) watcher.Dispose(); }
    }
}
'@
    }
    return [RawStarSorter.PreviewGuard]::new($rootPath, [string[]]$paths, $IgnoreFile)
}
function Confirm-PhotoReview($Guard, [string]$Message, [scriptblock]$VerifyContent, [switch]$AlreadyConfirmed) {
    if (-not $AlreadyConfirmed -and (Read-Host "$Message 输入 Y 执行，回车取消") -notmatch '^(y|yes|是)$') {
        Write-Host '已取消。'
        return $false
    }
    foreach ($directory in $Guard.Directories) { $null = Assert-LocalPath $Guard.Root $directory }
    if (-not [IO.Directory]::Exists($Guard.Root) -or -not $Guard.IsCurrent()) { throw '预览后文件发生变化。请重新选择此项查看最新预览。' }
    if (-not $Guard.HasNotifications -and $VerifyContent) {
        Write-Host '此目录未提供文件变更通知，正在重新核对本次操作所用的数据。'
        $null = & $VerifyContent
        if (-not $Guard.IsCurrent()) { throw '复核期间文件发生变化，请重新预览。' }
    }
    return $true
}
function Reset-PhotoRatingSession([hashtable]$Session) {
    if ($Session['Guard']) { $Session['Guard'].Dispose() }
    $Session.Clear()
}
function Read-PhotoJpgRatings($Files, [string]$ExifToolPath, [string]$PickExt = 'jpg') {
    $expectedType = if ($PickExt -in 'jpg', 'jpeg') { 'JPEG' } else { '' }
    Read-PhotoRatings $Files $ExifToolPath 'JPG/JPEG' $expectedType
}
function Read-PhotoRatings($Files, [string]$ExifToolPath, [string]$InputLabel, [string]$ExpectedType = '') {
    $ratings = @{}
    if (-not $Files.Count) { return $ratings }
    Write-Host "正在读取 $($Files.Count) 个 $InputLabel 的已保存星级。"
    $progress = "读取 $InputLabel 星级"
    if ($ExifToolPath) { $tool = (Get-Item -LiteralPath $ExifToolPath).FullName }
    elseif ([IO.File]::Exists((Join-Path $PSScriptRoot 'tools\exiftool\exiftool.exe'))) {
        $tool = Join-Path $PSScriptRoot 'tools\exiftool\exiftool.exe'
    }
    elseif ([IO.File]::Exists((Join-Path $PSScriptRoot 'exiftool.exe'))) { $tool = Join-Path $PSScriptRoot 'exiftool.exe' }
    else {
        $command = Get-Command exiftool -CommandType Application -ErrorAction SilentlyContinue
        if (-not $command) { throw '未找到 ExifTool。请保留完整 tools 文件夹，或使用 -ExifToolPath 指定。' }
        $tool = $command.Source
    }
    $argumentFile = [IO.Path]::GetTempFileName()
    $process = $null
    try {
        $arguments = [Collections.Generic.List[string]]::new()
        foreach ($argument in @('-charset', 'filename=UTF8', '-json', '-n', '-a', '-G1', '-q',
            '-XMP-xmp:Rating', '-IFD0:Rating', '-FileType', '-Error', '-Warning')) { $arguments.Add($argument) }
        foreach ($file in $Files) { $arguments.Add($file.FullName) }
        [IO.File]::WriteAllLines($argumentFile, $arguments, [Text.UTF8Encoding]::new($false))
        $startInfo = [Diagnostics.ProcessStartInfo]::new()
        $startInfo.FileName = $tool
        $startInfo.Arguments = '-@ "' + $argumentFile + '"'
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $true
        $startInfo.RedirectStandardOutput = $true
        $startInfo.RedirectStandardError = $true
        $startInfo.StandardOutputEncoding = [Text.Encoding]::UTF8
        $startInfo.StandardErrorEncoding = [Text.Encoding]::UTF8
        $startInfo.EnvironmentVariables['LC_ALL'] = 'C'
        $process = [Diagnostics.Process]::Start($startInfo)
        # 同时读取两个流，避免大量照片或警告使输出缓冲区阻塞。
        $outputTask = $process.StandardOutput.ReadToEndAsync()
        $errorTask = $process.StandardError.ReadToEndAsync()
        $readTimer = [Diagnostics.Stopwatch]::StartNew()
        while (-not $process.WaitForExit(1500)) {
            Write-Progress -Activity $progress -Status ("ExifTool 正在读取 {0} 个文件，已用 {1:N0} 秒" -f $Files.Count, $readTimer.Elapsed.TotalSeconds)
        }
        $output = $outputTask.GetAwaiter().GetResult()
        $errors = $errorTask.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 0) { throw "ExifTool 读取星级失败，未移动任何文件：`n$errors`n$output" }
        if ($errors.Trim()) { Write-Warning $errors.Trim() }
        # PowerShell 5.1 的 ConvertFrom-Json 会返回未展开的数组，直接赋值后再遍历。
        $entries = ConvertFrom-Json -InputObject $output
        foreach ($entry in $entries) {
            if ($entry.PSObject.Properties['ExifTool:Error'] -or $entry.PSObject.Properties['Error']) {
                throw "照片读取失败，未移动任何文件：$($entry.SourceFile)"
            }
            $sourcePath = [IO.Path]::GetFullPath([string]$entry.SourceFile)
            if ($ExpectedType -and $entry.'File:FileType' -ne $ExpectedType) {
                throw "文件不是有效的 $InputLabel，未移动任何文件：$sourcePath"
            }
            if ($ratings.ContainsKey($sourcePath)) { throw "ExifTool 返回重复照片：$sourcePath" }
            $property = $entry.PSObject.Properties['XMP-xmp:Rating']
            $source = 'Adobe XMP'
            if (-not $property) { $property = $entry.PSObject.Properties['IFD0:Rating']; $source = 'EXIF' }
            $rating = 0
            if ($property) {
                $value = [string]$property.Value
                # XMP 允许实数，但本工具只把 -1、0、1、2、3、4、5 当作明确的选片结果。
                $number = [decimal]0
                if (-not [decimal]::TryParse($value, [Globalization.NumberStyles]::Float,
                    [Globalization.CultureInfo]::InvariantCulture, [ref]$number) -or
                    $number -lt -1 -or $number -gt 5 -or $number -ne [Math]::Truncate($number)) {
                    throw "无效星级 $value，未移动任何文件：$sourcePath"
                }
                $rating = [int]$number
            }
            else { $source = '未评分' }
            $ratings[$sourcePath] = [pscustomobject]@{ Rating = $rating; Source = $source }
        }
        foreach ($file in $Files) {
            if (-not $ratings.ContainsKey($file.FullName)) { throw "未读到照片信息，未移动任何文件：$($file.FullName)" }
        }
        return $ratings
    }
    finally {
        if ($process) {
            try {
                if (-not $process.HasExited) { $process.Kill(); $process.WaitForExit() }
            }
            finally { $process.Dispose() }
        }
        Write-Progress -Activity $progress -Completed
        [IO.File]::Delete($argumentFile)
    }
}
function Read-PhotoRawRatings($Files, $Sidecars, [string]$ExifToolPath) {
    $ratings = @{}
    $sidecarRatings = @{}
    if ($Sidecars.Count) {
        $sidecarRatings = Read-PhotoRatings $Sidecars $ExifToolPath 'XMP' 'XMP'
    }
    $sidecarByBase = @{}
    foreach ($sidecar in $Sidecars) { $sidecarByBase[$sidecar.BaseName] = $sidecar }
    $embedded = [Collections.Generic.List[IO.FileInfo]]::new()
    foreach ($file in $Files) {
        $sidecar = $sidecarByBase[$file.BaseName]
        if ($sidecar -and $sidecarRatings[$sidecar.FullName].Source -ne '未评分') {
            $ratings[$file.FullName] = [pscustomobject]@{ Rating = $sidecarRatings[$sidecar.FullName].Rating; Source = '同名 XMP' }
        } else { $embedded.Add($file) }
    }
    $embeddedRatings = Read-PhotoRatings $embedded $ExifToolPath 'RAW'
    foreach ($key in $embeddedRatings.Keys) {
        $entry = $embeddedRatings[$key]
        if ($entry.Source -ne '未评分') { $entry.Source = 'RAW 内嵌 ' + $entry.Source }
        $ratings[$key] = $entry
    }
    return $ratings
}
function Get-SessionPhotoRatings([hashtable]$Session, [string]$Directory, [string]$Extension,
        [string]$Tool, $Files, [scriptblock]$ReadRatings, [string[]]$WatchDirectories = @(), [string]$Label = 'JPG') {
    $guard = $Session['Guard']
    if ($guard -and $Session['Directory'] -eq $Directory -and $Session['Extension'] -eq $Extension -and
        $Session['Tool'] -eq $Tool -and $guard.IsCurrent()) {
        $cached = $Session['Ratings']
        if ($cached.Count -ge $Files.Count) {
            $requested = @{}
            foreach ($file in $Files) {
                if (-not $cached.ContainsKey($file.FullName)) { break }
                $requested[$file.FullName] = $cached[$file.FullName]
            }
            if ($requested.Count -eq $Files.Count) {
                Write-Host "已复核 $Label 目录，沿用本次菜单读取的 $($Files.Count) 张照片星级。"
                return $requested
            }
        }
    }
    Reset-PhotoRatingSession $Session
    $guard = Start-PhotoReview $Directory $WatchDirectories
    try {
        $ratings = & $ReadRatings
        if (-not $guard.IsCurrent()) { throw "读取期间 $Label 目录发生变化。请保存完照片元数据后重新选择此项。" }
        if ($guard.HasNotifications) {
            $Session['Directory'] = $Directory
            $Session['Extension'] = $Extension
            $Session['Tool'] = $Tool
            $Session['Ratings'] = $ratings
            $Session['Guard'] = $guard
            $guard = $null
        }
        return $ratings
    }
    finally { if ($guard) { $guard.Dispose() } }
}
function Open-WorkflowLock([string]$Root) {
    $directory = Assert-LocalPath $Root (Join-Path $Root '.raw-star-sorter')
    [IO.Directory]::CreateDirectory($directory) | Out-Null
    $lockPath = Assert-LocalPath $Root (Join-Path $directory 'workflow.lock')
    try { return [IO.File]::Open($lockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None) }
    catch { throw '此照片目录正在整理或撤销，请等另一个窗口完成后重试。' }
}
function Flush-HistoryEvents($Writer) {
    $Writer.Flush()
    $Writer.BaseStream.Flush($true)
}
function Write-HistoryEvent($Writer, $Event, [switch]$Buffered) {
    $Writer.WriteLine((ConvertTo-Json -InputObject $Event -Depth 6 -Compress))
    if (-not $Buffered) { Flush-HistoryEvents $Writer }
}
function New-MoveHistory([string]$Root) {
    $name = (Get-Date -Format 'yyyyMMdd-HHmmss-fffffff') + '-' + [Guid]::NewGuid().ToString('N') + '.jsonl'
    $file = Join-Path (Join-Path $Root '.raw-star-sorter') $name
    $stream = [IO.File]::Open($file, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
    $writer = [IO.StreamWriter]::new($stream, [Text.UTF8Encoding]::new($false))
    try { Write-HistoryEvent $writer @{ Type = 'Header'; Version = 1; Root = $Root; CreatedUtc = [DateTime]::UtcNow.ToString('o') } }
    catch { $writer.Dispose(); throw }
    return [pscustomobject]@{ Path = $file; Writer = $writer }
}
function Read-MoveHistory([string]$File) {
    $events = [Collections.Generic.List[object]]::new()
    $lines = [IO.File]::ReadAllLines($File, [Text.Encoding]::UTF8)
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if (-not $lines[$i].Trim()) { continue }
        try { $events.Add((ConvertFrom-Json -InputObject $lines[$i])) }
        catch {
            # A power loss may truncate the last append; intents are flushed before moving.
            if ($i -eq $lines.Count - 1) { Write-Warning "忽略操作记录末尾未写完的一行：$File" }
            else { throw "操作记录损坏，请人工检查：$File" }
        }
    }
    if (-not $events.Count -or $events[0].Type -ne 'Header' -or $events[0].Version -ne 1) { throw "不支持的操作记录：$File" }
    return ,$events
}
function Export-PlanCsv($Items, [string]$File) {
    $full = [IO.Path]::GetFullPath($File)
    if ([IO.Path]::GetExtension($full) -ne '.csv') { throw '清单文件必须以 .csv 结尾。' }
    if (-not [IO.Directory]::Exists([IO.Path]::GetDirectoryName($full))) { throw "清单所在文件夹不存在：$full" }
    # CreateNew refuses existing files, including photos; quote formula-like cells for spreadsheet users.
    $rows = foreach ($item in $Items) {
        $row = [ordered]@{}
        foreach ($property in $item.PSObject.Properties) {
            $value = [string]$property.Value
            if ($value -match '^[=+@\-\t\r\n]') { $value = "'" + $value }
            $row[$property.Name] = $value
        }
        [pscustomobject]$row
    }
    $lines = if (@($rows).Count) { @($rows | ConvertTo-Csv -NoTypeInformation) } else { @('"Status"') }
    $stream = [IO.File]::Open($full, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
    $writer = [IO.StreamWriter]::new($stream, [Text.UTF8Encoding]::new($true))
    try { foreach ($line in $lines) { $writer.WriteLine($line) } }
    finally { $writer.Dispose() }
    Write-Host "完整清单：$full"
}
