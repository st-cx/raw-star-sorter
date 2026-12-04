# RAW Star Sorter

English · [简体中文](README.zh-CN.md) · [Download](https://github.com/st-cx/raw-star-sorter/releases/latest)

## Photo Culling Studio

Launch `选片工作台.exe` and open a shoot. Press G for the contact sheet, then double-click a frame to review it. P and X keep or reject a shot and advance, 0–5 set stars, and Ctrl+Z undoes a mark. Offline screening can flag focus, blur and subject candidates. Review the file list before exporting or moving photos. The Tools menu also opens the classic workflow. [Studio guide (Chinese)](studio/使用说明.md) · [Build from source](studio/BUILD.md)

## Classic pairing and rating tools

Rate your JPEGs or RAW files in Bridge, Lightroom, or Camera Raw and save their metadata. This Windows toolkit organizes RAW files and existing XMP sidecars into folders named `0` through `5`. The menu defaults to Nikon NEF. Script options also support other RAW extensions.

## Start with your photo batch

Drag the batch folder onto `00-选片工具.bat` or double-click the launcher to select a folder. The console presents three everyday actions.

| Home screen | When to use it | What happens |
| --- | --- | --- |
| **1 Prepare ratings** | You have loose JPEG and NEF pairs | Preview and confirm matching. Rate the JPEGs in `matched_jpg` and save the ratings to disk. |
| **2 Organize by rating** | You have rated JPEGs, NEFs or a mixture of both | Read one plan, see the counts and sample moves, then choose what to do. A RAW-only shoot can start here. |
| **3 Merge and export** | You need photos in a delivery folder | Combine existing star folders, collect same-name pairs, or copy selected photos above a rating threshold. |

### Use the rating preview

- **Y** moves eligible RAW files and their existing XMP companions into the correct star folders. JPEGs stay in place. Enter returns to the home screen.
- **S** is offered when eligible JPEG pairs exist. Confirm with **Y** to organize the RAW files and synchronize the paired JPEG ratings and tags. Already organized pairs also qualify. The tool backs up targets that need writing.
- **C** saves the displayed plan as a new CSV in the batch folder and returns home.
- Unpaired RAW files participate alongside paired photos. The scan covers the batch root, `matched_nef`, `unmatched_nef` and the numbered folders. A saved rating in the existing same-name XMP takes precedence over the embedded RAW rating. An explicit zero goes to `0`. Missing ratings stay in place by default and rejected photos are skipped. Loose JPEG/NEF pairs at the root are flagged for preparation with **1**.

### Merge and export

| After choosing 3 | Inputs | Destination |
| --- | --- | --- |
| **1 Combine star folders** | Top-level JPEG, NEF and XMP files in the selected folders | One flat folder. Enter selects stars 1–5. Lists and ranges such as `4,5` or `2-4` are supported. |
| **2 Collect matching JPEG and NEF files** | Same-name pairs in the batch root, matching folders and star folders, with existing XMP companions | Select ratings first. Enter defaults to 1–5 and leaves zero-star photos in place. Choose `1` for a flat folder or `2` for one folder per rating. |
| **3 Export selected copies** | Explicitly rated photos at or above a minimum rating, default 4 | Copy JPEG, RAW with existing XMP, or both to a new folder. Prior star organization is optional. |

Both merges ask for copy (**C**, the default) or move (**M**) each time. Choose a new destination, review the counts and enter **Y**. A cross-volume move verifies SHA-256 before releasing each source. After an interruption, enter **3 → 1** or **3 → 2** in the same batch and choose **Y** to resume. **R** restores the files while the destination is still unpublished.

Both pair layouts apply the same filter. A pair stays in place if either file is already in an unselected star folder. Otherwise the saved JPEG rating determines inclusion. A missing rating falls back to the numeric folder containing the NEF, then the JPEG. An XMP beside the NEF takes precedence over another unique same-name XMP in scope. Choose **A** at the rating prompt for all pairs. The flat layout then pairs by name alone. The grouped layout places zero-rated, unrated and rejected photos in `0`, `未评分` and `拒绝`.

### Tools and settings

Open **T** on the home screen. Choose **1** to undo the most recent rating-based move, **2** to check tag synchronization for organized pairs, **3** to gather `_original` backups, **4** to set the missing-rating policy, **5** to change batches or **H** for help. Submenu **0** returns home and home **0** exits.

The home screen does not scan metadata. The rating preview shows up to 20 photo groups. Confirmation uses the displayed plan and checks for changes to its sources and destinations. Where file change notifications are unavailable, the tool rechecks the underlying data. Valid cached ratings can be reused within the same menu session.

For a JPEG whose only sync field is an explicit Adobe XMP rating, matching rating and rating percentage allow a target to be skipped. Other tags or ambiguous metadata use the full writer. Read-only targets that need writing and targets blocked by an ExifTool temporary file are reported per file. The results CSV records independent `RawStatus` and `SidecarStatus` values. The first backup copies a complete original.

The standalone BAT filenames keep their own numbering. **03 / 04** preview or execute the moves. **05 / 06** preview or execute organization with metadata synchronization. The standalone execution launchers run directly. They place unrated paired JPEGs in zero by default and skip unrated unpaired RAWs. Use `-UnratedAction Skip` to skip all unrated photos.

## Setup

Requires Windows PowerShell 5.1 or 7 and [ExifTool](https://exiftool.org/). BAT launchers use Windows PowerShell 5.1.

1. [Download the release ZIP](https://github.com/st-cx/raw-star-sorter/releases/latest) and extract the entire folder.
2. Download ExifTool for Windows. Rename `exiftool(-k).exe` to `exiftool.exe`, keep the complete `exiftool_files` folder alongside it, and place both here:

   ```text

   toolkit/
     00-选片工具.bat
     tools/exiftool/
       exiftool.exe
       exiftool_files/
   ```

   Alternatively, put ExifTool on PATH or pass `-ExifToolPath 'D:\ExifTool\exiftool.exe'`. ExifTool is not bundled. See [dependency setup](toolkit/tools/README.md).
3. Double-click `toolkit/00-选片工具.bat` and select the **photo batch root**, or drag that folder onto the BAT file.

Upgrading from v1.0: replace toolkit scripts, preserving `tools/exiftool` and all photos. Main menu numbers have changed. Older numbered BAT launchers remain available; 05/06 now preview or execute organization plus synchronization, and 07 undoes the last organization.

## Batch folders

```text
photo-batch/
  matched_jpg/       JPEG rating sources for organization
  matched_nef/       RAW/XMP awaiting organization or skipped
  unmatched_nef/     RAW files without a JPEG match
  0/ ... 5/         Organized RAW/XMP files
  .raw-star-sorter/  Local move history; keep it for undo
```

Matching uses the same base filename, not capture time or image similarity.

## Ratings and reports

| Embedded JPEG rating | Behavior |
| --- | --- |
| Missing tag | Menu default: skip. Optional `Zero` policy sends it to `0`. |
| Explicit `0` | Move to `0`; counted separately from missing ratings. |
| Integer `1`–`5` | Move to that numeric folder. |
| Rejected `-1` | Skip; never delete or reverse an earlier organization. |
| Invalid rating, corrupt JPEG, ambiguous filename, destination conflict | Stop before moving. |

Paired photos use saved JPEG metadata, with `XMP-xmp:Rating` preferred over `IFD0:Rating`. Unpaired RAW photos use the existing same-name XMP, then the embedded RAW tags in the same order. Save ratings to disk before organizing.

CSV `Status` values: `Planned`, `AlreadySorted`, `UnratedSkipped`, `Rejected`, and `MissingRaw`. `RatingSource` distinguishes Adobe XMP, EXIF, and missing metadata (`未评分`). This CSV is a **pre-execution plan**, not a completion receipt. Ordinary previews do not write files. Explicit report export creates only a new CSV and refuses to overwrite an existing file.

## Undo and interruption

**T → 1** reverses the most recent star organization that has not been undone. Repeat to step back through older operations. All reverse destinations are checked first; occupied original paths, missing files, or paths outside the batch stop undo without overwriting. Interrupted undo can be retried.

- Undo restores **RAW/XMP locations only**, retaining current contents and later edits.
- Initial matching, metadata edits, and selected copies are not undone. Newly created empty star folders remain.
- Integrated synchronization stores first backups in `.raw-star-sorter/metadata-backups/first`, retaining relative paths and the `_original` suffix. They remain there after undo. Existing backups for the same path are reused, not refreshed. Moving a photo to another rating folder may create another path-specific backup.
- A failed move attempts to roll back the current photo group. Earlier completed groups can be undone afterward; the whole batch is not one atomic transaction.
- Do not edit `.raw-star-sorter` history. Renaming or relocating the batch root prevents automatic use of its older history.
- New organization/undo operations are mutually exclusive per batch. Avoid moving files from other software during an operation. Linked directories, junctions, and symbolic links are refused.

Move history is not a photo backup. Keep independent backups of important originals.

## Export selected copies

**3 → 3** asks for the minimum rating (default 4), JPEG / RAW+XMP / both, and a **new, nonexistent** destination folder. Its parent folder must already exist. Preview, confirm, and copy; prior star organization is not required. Only explicitly rated photos qualify. JPEG-only mode can export photos without a RAW match.

Copies are staged in a unique sibling directory; the final destination appears only after every copy succeeds. On failure, the temporary copy directory is reported for inspection and cleanup. Source files are unchanged. This feature does not resize, convert, or watermark images.

## PowerShell commands

Run from this tool directory:

```powershell
# Direct sorter default is Zero for compatibility; the menu defaults to Skip
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip -DryRun
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip

# One rating snapshot for organization and sync; keeps missing fields and backups
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip -SyncTags

# Complete plan; no photo moves, CSV must not exist
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -DryRun -ReportPath 'D:\Photos\plan.csv'

# Undo preview and execution
.\undo-last-sort.ps1 -Path 'D:\Photos\Trip' -DryRun
.\undo-last-sort.ps1 -Path 'D:\Photos\Trip'

# Copy 4- and 5-star RAW, XMP, and JPEG files
.\export-selected.ps1 -Path 'D:\Photos\Trip' -Destination 'D:\Photos\Selected' -MinRating 4 -Format Both
```

Scripts support `-PassThru` for result objects and `-Verbose` for details. Without `-Path`, processing scripts target their own directory; the main menu opens a folder picker. If execution policy blocks the launcher, use `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1` for that process only.

Other RAW formats: initial matching supports `photo-sort.ps1 -SourceExt arw`; organization/export support `-RawExt arw -RawSourceDir matched_arw`. The menu defaults to NEF; use script options for other formats.

`-SidecarExt ''` disables sidecar handling, including XMP writes during integrated synchronization. `-SyncTags` accepts XMP sidecars or disabled sidecars only; other extensions can be organized separately but cannot be combined with integrated synchronization.

## Metadata compatibility options

Organization moves files only unless `-SyncTags` is specified. Synchronization copies ratings, color labels, ordinary/hierarchical keywords, title, description, creator, copyright, and IPTC keywords. It does not copy camera/exposure tags or Camera Raw adjustments. Writes are not transactional: failures can leave some files modified. Inspect the result CSV and backups before retrying.

The integrated entry preserves target values for fields absent in the JPEG, stores first backups centrally before writing any metadata, writes a per-photo result CSV, and retains modification timestamps after confirmed success. The CSV includes `RawBackup` and `SidecarBackup` paths. The advanced `sync-tags-to-nef.ps1` retains its legacy defaults: clear missing fields and omit backups. Add `-KeepMissingTags -CentralBackup` for centralized backups, or `-KeepBackup` for adjacent backups; these backup switches are mutually exclusive. Other options include `-SkipSidecars`, `-BatchSize`, and `-RatingFromFolder`. **Only explicit `-RatingFromFolder` uses folder names as ratings.**

**T → 3** and `08-整理原文件备份.bat` preview and collect existing `_original` backups. Recognized photo/XMP backups with an existing adjacent working file move to `metadata-backups/first`. Collisions go into a unique `imported` directory without replacing previous backups. A CSV records both paths. Missing working files and linked directories are skipped. This preserves backup data and does not reclaim disk space. Refresh Bridge after archiving; recursive views must exclude `.raw-star-sorter`. Undo restores photo positions only, not metadata. For manual recovery, copy a backup into a separate recovery folder and remove its final `_original` suffix before inspecting it.

`star-folder-swap.ps1` remains available for the old workflow with manually relocated JPEGs; the new menu does not use it.

## Tests

```powershell
# From this toolkit directory in the local installation. Tests use Python and Pillow.
python ..\tests\test_workflow.py --toolkit . --exiftool .\tools\exiftool\exiftool.exe
python ..\tests\test_workflow.py --toolkit . --shell pwsh.exe --exiftool .\tools\exiftool\exiftool.exe
```

Tests generate temporary JPEGs, RAW byte sentinels, and TIFF/XMP fixtures. Coverage includes ratings, rerating, previews, conflicts, file locks, undo/interruption, path boundaries, sync consistency, CSV, selected copies, and menu confirmation/cancellation. TIFF metadata tests do not establish genuine RAW write compatibility for every camera model. The folder picker is supplied by Windows; console flows are tested with scripted input.

## License

[MIT](LICENSE). ExifTool retains its own license. This project is independent of Adobe and Nikon.
