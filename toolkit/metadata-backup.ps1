#requires -Version 5.1
# Imported by the synchronizer and the backup organizer. No writes at import.
. (Join-Path $PSScriptRoot 'workflow-common.ps1')

function Get-MetadataBackupRoot([string]$Root) {
    return (Assert-LocalPath $Root (Join-Path $Root '.raw-star-sorter\metadata-backups'))
}

function Save-MetadataBackup([string]$Root, [string]$File, [string]$BackupRoot = '') {
    $source = Assert-LocalPath $Root $File
    $prefix = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    $relative = $source.Substring($prefix.Length)
    if (-not $BackupRoot) { $BackupRoot = Get-MetadataBackupRoot $Root }
    $destination = Assert-LocalPath $Root ([IO.Path]::Combine($BackupRoot, 'first', ($relative + '_original')))
    if ([IO.File]::Exists($destination)) { return $destination }
    if ([IO.Directory]::Exists($destination)) { throw "备份位置被占用：$destination" }
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($destination)) | Out-Null
    $temporary = $destination + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
    $inputStream = $null
    $outputStream = $null
    try {
        # Deny changes to the source while copying. Publish only a fully flushed copy.
        $inputStream = [IO.File]::Open($source, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
        $time = [IO.File]::GetLastWriteTimeUtc($source)
        $outputStream = [IO.File]::Open($temporary, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        $inputStream.CopyTo($outputStream)
        $outputStream.Flush($true)
        $outputStream.Dispose(); $outputStream = $null
        [IO.File]::SetLastWriteTimeUtc($temporary, $time)
        [IO.File]::Move($temporary, $destination)
    }
    finally {
        if ($outputStream) { $outputStream.Dispose() }
        if ($inputStream) { $inputStream.Dispose() }
        if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
    }
    return $destination
}

function Get-OriginalBackupPlan([string]$Root, [string]$ScanPath = '') {
    $null = Assert-LocalPath $Root $Root
    $files = [Collections.Generic.List[object]]::new()
    $skipped = [Collections.Generic.List[string]]::new()
    $directories = [Collections.Generic.Stack[string]]::new()
    if (-not $ScanPath) { $ScanPath = $Root }
    $scan = Assert-LocalPath $Root $ScanPath
    if (-not [IO.Directory]::Exists($scan)) { throw "扫描文件夹不存在：$scan" }
    $internal = Assert-LocalPath $Root (Join-Path $Root '.raw-star-sorter')
    if ($scan -eq $internal -or $scan.StartsWith($internal + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw '请选择照片目录，不能再次整理集中备份目录。'
    }
    $directories.Push($scan)
    $prefix = $Root.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    while ($directories.Count) {
        $directory = $directories.Pop()
        foreach ($item in Get-ChildItem -LiteralPath $directory -Force) {
            if ($item.PSIsContainer) {
                if ($item.Name -in @('.raw-star-sorter', '.git', 'tools', '$RECYCLE.BIN')) { continue }
                if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                    $skipped.Add("跳过链接目录：$($item.FullName)"); continue
                }
                $directories.Push($item.FullName)
                continue
            }
            # Only known photo/sidecar backup suffixes. Never touch arbitrary *_original files.
            if ($item.Name -notmatch '\.(nef|nrw|arw|cr2|cr3|crw|dng|raf|orf|rw2|pef|srw|jpg|jpeg|tif|tiff|xmp)_original$') { continue }
            $source = Assert-LocalPath $Root $item.FullName
            $current = $source.Substring(0, $source.Length - '_original'.Length)
            if (-not [IO.File]::Exists($current)) {
                $skipped.Add("同目录没有对应现用文件，保留备份：$source"); continue
            }
            $null = Assert-LocalPath $Root $current
            $files.Add([pscustomobject]@{ Source = $source; Relative = $source.Substring($prefix.Length); Current = $current; Bytes = $item.Length; LastWriteTicks = $item.LastWriteTimeUtc.Ticks })
        }
    }
    return [pscustomobject]@{ Files = $files.ToArray(); Skipped = $skipped.ToArray() }
}
