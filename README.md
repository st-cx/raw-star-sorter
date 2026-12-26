# RAW Star Sorter

**English** | [简体中文](./README.zh-CN.md)

**Rate JPEGs once and sort the matching RAW files and XMP sidecars by star rating.** Cull in Adobe Bridge, Lightroom, or Camera Raw. This Windows toolkit organizes the originals into folders `0` through `5`. Run it again after rerating, or copy your four- and five-star picks straight to a delivery folder.

[Download](https://github.com/st-cx/raw-star-sorter/releases/latest) · [Setup](#setup) · [First batch](#first-batch) · [Undo and interruption](#undo-and-interruption) · [PowerShell commands](#powershell-commands)

> **Choose 3 to move files. Choose 4 only if you also want to write metadata.** Both preview the changes and leave JPEGs in place. Menu 6 restores only the RAW and XMP locations changed by star sorting. It cannot undo metadata writes or initial matching. Back up important originals separately and try a few copies first.

## Where does my photo go?

Suppose you saved ★★★★☆ in `matched_jpg\DSC_0123.JPG`. Its matching `DSC_0123.NEF` and `DSC_0123.XMP` are still in `matched_nef`. Pick one of these actions.

| Main menu | Result for this photo |
| --- | --- |
| **2 · Preview** | See the planned destination `4\`, totals, and up to 20 example groups. No files change. |
| **3 · Sort** | Move the NEF and its existing XMP to `4\`. Their contents stay intact. |
| **4 · Sort and sync** | Perform the moves in 3, then check the NEF and existing XMP. Back up files that need changes before writing ratings and tags. Originals already in `4\` are checked too. |
| **7 · Copy picks** | Choose a minimum rating of 4 and format `B` to copy the JPEG, NEF, and existing XMP to a new folder. Originals stay in place. You can skip sorting entirely. |

Change this JPEG to five stars, save, and choose **3** again. The original moves from `4\` to `5\`. Now choose **6** to move it back to `4\`. The JPEG keeps its five-star rating.

## Setup

Use Windows PowerShell 5.1 or PowerShell 7 and [ExifTool](https://exiftool.org/). BAT launchers use Windows PowerShell 5.1. The scripts process photos locally and make no network requests. The menu defaults to Nikon NEF. Script options support other RAW extensions.

1. [Download the release ZIP](https://github.com/st-cx/raw-star-sorter/releases/latest), such as `raw-star-sorter-v1.2.0.zip`, and extract the entire archive.
2. Download ExifTool for Windows separately. Rename `exiftool(-k).exe` to `exiftool.exe` and keep the full `exiftool_files` folder beside it.

   ```text
   toolkit/
     00-选片工具.bat
     tools/exiftool/
       exiftool.exe
       exiftool_files/
   ```

   Alternatively, add ExifTool to PATH or pass `-ExifToolPath 'D:\ExifTool\exiftool.exe'` to the scripts. ExifTool is a separate download. See [dependency setup](toolkit/tools/README.md).
3. Drag the **photo batch root** onto `toolkit/00-选片工具.bat` or double-click the launcher and select that root. Avoid choosing just the `matched_jpg` subfolder.

Upgrading from v1.0? Replace the toolkit scripts and keep `tools/exiftool` and your photos. Main menu numbers have changed. See [standalone BAT launchers](#standalone-bat-launchers) for the separate numbering scheme.

## First batch

1. **Match files.** For loose NEF and JPEG files, use menu **1** to preview and confirm. It scans only the root level and pairs matching base filenames. XMP follows the NEF. Unpaired JPEGs stay in the root by default. Skip this step if you already have `matched_jpg` and `matched_nef`.
2. **Save ratings to the JPEGs.** Rate the files in `matched_jpg` in your Adobe app. In Lightroom Classic, use **Metadata → Save Metadata to File**. Ratings stored only in the Lightroom catalog are invisible to the sorter.
3. **Check ratings and destinations.** Choose **2** for totals or **5** to export the full plan. If a rating is missing, verify the metadata in the JPEG and the matching RAW filename.
4. **Confirm the operation.** Choose **3** or **4**, review the preview, then type `Y` to proceed or press Enter to cancel. Use **C** for a read-only sync check of sorted photos and a separate count of groups still awaiting moves.

```text
photo-batch/
  matched_jpg/       JPEG rating sources stay here during sorting
  matched_nef/       RAW and XMP files awaiting sorting or skipped
  unmatched_nef/     RAW files without a matching JPEG
  0/ ... 5/          Sorted RAW and XMP files
  .raw-star-sorter/  History and centralized backups, needed for undo
```

Menu and console prompts are in Chinese. Use **8** to toggle the missing-rating policy, **9** to change batches, **H** for help, and **0** to exit. Matching relies on filenames alone, without guessing from capture times or image similarity.

## Ratings and reports

| Embedded JPEG rating | Behavior |
| --- | --- |
| Missing tag | The menu skips it by default. The optional `Zero` policy sends it to `0`. |
| Explicit `0` | Move to `0`. Counted separately from missing ratings. |
| Integer `1`–`5` | Move to that numeric folder. |
| Rejected `-1` | Skip the photo without deleting it or undoing an earlier move. |
| Invalid rating, corrupt JPEG, ambiguous filename, destination conflict | Stop before moving. |

`XMP-xmp:Rating` takes precedence, with `IFD0:Rating` as fallback. Only embedded JPEG metadata is read. Lightroom catalogs, RAW ratings, external XMP ratings, flags, and color labels are not rating sources.

Use **5** to write a new CSV to the batch directory. Each JPEG gets a row with current paths, planned destinations, and skip reasons. `Status` can be `Planned`, `AlreadySorted`, `UnratedSkipped`, `Rejected`, and `MissingRaw`. `RatingSource` distinguishes Adobe XMP, EXIF, and missing metadata (`未评分`). This CSV records the **pre-execution plan**. Check the actual results after running the operation. Ordinary previews do not write files. Explicit report export creates only a new CSV and refuses to overwrite an existing file.

## Undo and interruption

Menu **6** previews the most recent star sort. Confirm to reverse the moves, then repeat to step back through older operations. The tool checks all return paths first. Occupied original paths, missing files, or paths outside the batch stop undo without overwriting. Interrupted undo can be retried.

- Undo restores **RAW/XMP locations only**, retaining current contents and later edits.
- Initial matching, metadata edits, and selected copies are not undone. Newly created empty star folders remain.
- Integrated synchronization stores first backups in `.raw-star-sorter/metadata-backups/first`, retaining relative paths and the `_original` suffix. They remain there after undo. Existing backups for the same path retain the first copy. Moving a photo to another rating folder may create another path-specific backup.
- A failed move attempts to roll back the current photo group. Earlier completed groups can be undone afterward. The whole batch is not one atomic transaction.
- Do not edit `.raw-star-sorter` history. Renaming or relocating the batch root prevents automatic use of its older history.
- New organization/undo operations are mutually exclusive per batch. Avoid moving files from other software during an operation. Linked directories, junctions, and symbolic links are refused.

Keep independent backups of important originals in addition to the move history.

## Export selected copies

Menu **7** asks for the minimum rating (default 4), format (`J` for JPEG, `R` for RAW+XMP, or `B` for both, the default), and a **new, nonexistent** destination folder. Its parent folder must already exist. Preview, confirm, and copy. Prior star organization is not required. Only explicitly rated photos qualify. JPEG-only mode can export photos without a RAW match.

Copies are staged in a unique sibling directory. The final destination appears only after every copy succeeds. On failure, the temporary copy directory is reported for inspection and cleanup. Source files are unchanged. This feature does not resize, convert, or watermark images.

## Combine photos

Menus **10** and **11** ask whether to copy or move each time. Choose `C` to copy (the default) or `M` to move the originals. Accept the suggested name or enter a new name or full path for a new folder in this batch or on another drive. Check the counts, sample files, and destination, then type `Y` to proceed or press Enter to cancel.

- **10 combines existing star folders.** Press Enter for 1–5 stars or enter `2-4` or `1,3,5`. It collects top-level JPG, JPEG, NEF, and XMP files from the selected folders into one flat directory. It leaves zero-star photos, subfolders, backups, and ExifTool temporary files alone. Use 11 to include JPEGs still in `matched_jpg`.
- **11 matches JPEG and NEF pairs.** Press Enter for `1-5` or enter `4,5` or `2-4`. The tool looks for matching filenames in the batch root, matching folders, and star folders. If either file is in an unselected star folder, the pair stays in place. Explicit zero ratings are skipped. Enter `A` to include all pairs, including zero, unrated, and rejected photos.
- **Choose a layout.** If you selected four and five stars, choose **1** for a flat folder or **2** for separate `4` and `5` folders. Both use the saved JPEG rating. If it is missing, the NEF’s numeric folder takes precedence, followed by the JPEG’s. Otherwise the pair is unrated. Selecting `A` then **1** matches by filename alone. Selecting `A` then **2** puts zero-rated, unrated, and rejected pairs in `0`, `未评分`, and `拒绝` respectively.
- **XMP travels with the pair.** The sidecar next to the NEF takes precedence, followed by a unique matching XMP in scope. Sidecars in unselected star folders and unpaired photos stay in place. The preview reports pairs, files, and skipped items. Ambiguous matches show the conflicting paths.
- **A move changes the source location.** Copy if you want to keep using menus 3 and 4 on the original batch. Cross-volume moves verify SHA-256 before removing the source file. If a move is interrupted, reopen 10 or 11 on the same batch. Choose `Y` to resume or `R` to return the files while the destination is still unpublished. Menu 6 only undoes star sorting.

## Large batches and sync checks

Menus 3 and 4 show scan progress immediately. On the first scan, ExifTool reads ratings from the JPEGs. Options 2, 3, 4, 5, and 7 can reuse those ratings while the menu stays open and the monitored JPEG directory is unchanged. Changes trigger a new read. Switching batches or exiting clears the cache.

If a source or destination directory changes after the preview, the menu asks you to preview again. On file systems without change notifications, it rereads the data required for the operation at confirmation.

Menu 4 uses the same JPEG ratings for sorting and syncing. An old folder name cannot override a new rating. Rejected photos, missing RAW files, and skipped unrated photos are excluded. The preview shows planned moves and candidate sync targets. After confirmation, the tool reads the tags and reports matching, pending, and blocked targets, then shows backup and writing progress. Backing up complete originals for the first time takes longer for larger batches and slower disks.

### Why does one file need a write while another can be skipped?

When the only field to sync is an explicit Adobe XMP rating, the tool checks the XMP rating and rating percentage in each eligible RAW and XMP separately. Both must match for `AlreadySynced`, including a percentage of zero for zero stars. Missing or mismatched values require a write. Color labels, keywords, multilingual text, and other combinations that cannot be compared fully use the regular writer. Menu C includes them in the pending count.

A target that needs writing is `Blocked` if it is read-only on Windows or has an existing `_exiftool_tmp` file. The results CSV reports `RawStatus` and `SidecarStatus` independently. A missing sidecar is `Absent`. A writable file can still succeed if the other target is blocked. A leftover temporary file may contain complete output from an interrupted replacement. Check the original and its first backup before cleaning up.

## Blank _original files in Bridge

`DSC_1234.NEF_original` is a full backup made by ExifTool before editing metadata. It uses roughly as much disk space as the original. Collecting backups tidies the working folders without reclaiming storage. Refresh Bridge afterward. Exclude `.raw-star-sorter` from recursive views or open an individual star folder.

Choose **B** or drag the batch root onto `08-整理原文件备份.bat`. Review the counts, size, and skip reasons, then type `Y`.

- Only recognized photo or XMP backups ending in `_original` with an adjacent working file qualify. Missing working files, unknown extensions, and linked directories are skipped.
- First backups move to `metadata-backups/first` and are reused on later syncs. Collisions go to a unique run folder under `metadata-backups/imported/` without replacing any backup.
- Each run records the old and new paths in `归档清单.csv`. If a move fails, the tool attempts to roll back completed moves. After a power loss, check both locations against the manifest.
- To recover content, keep the working file, copy the backup into a separate recovery folder, and remove the final `_original` suffix before inspecting it. Avoid overwriting working photos. Undo restores file locations only.

Preview with `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\organize-backups.ps1 -Path 'D:\照片' -DryRun`. Remove `-DryRun` to execute.

`star-folder-swap.ps1` remains available for the older workflow with manually relocated JPEGs. The current menu does not invoke it.

## Standalone BAT launchers

**Main menu 3 corresponds to 03/04. Main menu 4 corresponds to 05/06.** Standalone 04 and 06 execute immediately. Open the main menu for a preview and confirmation prompt. Standalone launchers reread the JPEGs on each run.

| BAT prefix | Action |
| --- | --- |
| 00 | Open the main menu. Accepts a dragged batch folder. |
| 01 / 02 | 01 creates folders 0–5, which sorting also creates as needed. 02 matches NEF and JPEG files. Press Enter to start or N to cancel. |
| 03 / 04 | Preview / move RAW and existing XMP files according to JPEG ratings. |
| 05 / 06 | Preview / execute sorting, centralized backup, tag writing, and CSV reporting. |
| 07 / 08 | 07 immediately undoes the last star sort. 08 previews backup collection and waits for Y. |

The main menu skips JPEGs with no saved rating. Standalone 03–06 default to zero for compatibility. Pass `-UnratedAction Skip` for the menu policy. When calling 02–07 from the command line, specify the batch with `-Path "D:\照片\本次拍摄"`. Without it, they process the script directory.

## PowerShell commands

Run individual commands from `toolkit/`. Some examples move files, write metadata, or undo changes. Review the `-DryRun` previews first and avoid pasting the whole block.

```powershell
# Direct sorter default is Zero for compatibility. The menu defaults to Skip
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip -DryRun
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip

# Sort and sync from the same ratings, preserving target-only fields and first backups
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip -SyncTags

# Complete plan. No photo moves, CSV must not exist
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -DryRun -ReportPath 'D:\Photos\plan.csv'

# Undo preview and execution
.\undo-last-sort.ps1 -Path 'D:\Photos\Trip' -DryRun
.\undo-last-sort.ps1 -Path 'D:\Photos\Trip'

# Copy 4- and 5-star RAW, XMP, and JPEG files
.\export-selected.ps1 -Path 'D:\Photos\Trip' -Destination 'D:\Photos\Selected' -MinRating 4 -Format Both

# Preview four- and five-star pairs in separate folders, as in menu 11
.\merge-photos.ps1 -Path 'D:\Photos\Trip' -Mode Pairs -Stars '4,5' -Layout ByRating -DryRun
```

Scripts support `-PassThru` for result objects and `-Verbose` for details. Without `-Path`, processing scripts target their own directory. The main menu opens a folder picker. If execution policy blocks the launcher, use `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1` for that process only.

The interactive menu 11 defaults to 1–5 stars. Calling `merge-photos.ps1 -Mode Pairs` non-interactively without `-Stars` includes all pairs.

For other RAW formats, initial matching supports `photo-sort.ps1 -SourceExt arw`. Organization/export support `-RawExt arw -RawSourceDir matched_arw`. The menu defaults to NEF. Use script options for other formats.

`-SidecarExt ''` disables sidecar handling, including XMP writes during integrated synchronization. `-SyncTags` accepts XMP sidecars or disabled sidecars only. Other extensions can be organized separately but cannot be combined with integrated synchronization.

## Metadata compatibility options

Organization moves files only unless `-SyncTags` is specified. Synchronization copies ratings, color labels, ordinary/hierarchical keywords, title, description, creator, copyright, and IPTC keywords. It does not copy camera/exposure tags or Camera Raw adjustments. A failed write can leave some files modified. Inspect the result CSV and backups before retrying.

The integrated entry preserves target values for fields absent in the JPEG, stores first backups centrally before writing any metadata, writes a per-photo result CSV, and retains modification timestamps after confirmed success. The CSV includes `RawBackup` and `SidecarBackup` paths. If a backup fails, writing stops before any metadata changes.

The advanced `sync-tags-to-nef.ps1` script clears missing fields and skips backups by default. Add `-KeepMissingTags -CentralBackup` for centralized backups, or `-KeepBackup` for adjacent backups. These backup switches are mutually exclusive. Other options include `-SkipSidecars`, `-BatchSize`, and `-RatingFromFolder`. **Only explicit `-RatingFromFolder` uses folder names as ratings.**

## Tests

```powershell
# Run from toolkit/ in the source checkout with Python and Pillow.
python ..\tests\test_workflow.py --toolkit . --exiftool .\tools\exiftool\exiftool.exe
python ..\tests\test_workflow.py --toolkit . --shell pwsh.exe --exiftool .\tools\exiftool\exiftool.exe
```

Tests generate temporary JPEGs, RAW byte sentinels, and TIFF/XMP fixtures. Coverage includes ratings, rerating, previews, conflicts, file locks, undo/interruption, path boundaries, sync consistency, CSV, selected copies, and menu confirmation/cancellation. TIFF metadata tests do not establish genuine RAW write compatibility for every camera model. The folder picker is supplied by Windows. Console flows are tested with scripted input.

## License

[MIT](LICENSE). ExifTool retains its own license. This project is independent of Adobe and Nikon.
