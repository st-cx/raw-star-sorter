# RAW Star Sorter · RAW 星级归档工具

**简体中文** | [English](./README.md)

**给 JPG 打一次星，就能把同名 RAW 和 XMP 按星级分好。** 用 Adobe Bridge、Lightroom 或 Camera Raw 选片，再用这个 Windows 工具把原片分进 `0` 到 `5` 文件夹。改星后可重新归类，也可以直接复制四、五星成片交付。

[下载最新版](https://github.com/st-cx/raw-star-sorter/releases/latest) · [安装](#安装) · [第一次选片](#第一次选片) · [撤销与中断](#撤销与中断) · [PowerShell 用法](#powershell-用法)

> **只整理文件选 3，需要写入元数据才选 4。** 两者都先预览，JPG 留在原处。菜单 6 只还原星级归类时移动的 RAW 和 XMP 的位置，无法撤回标签写入或首次匹配。请先独立备份重要原片，首次使用时用几张副本试跑。

## 一张照片会去哪里

假设你在 `matched_jpg\DSC_0123.JPG` 里保存了 ★★★★☆，对应的 `DSC_0123.NEF` 和 `DSC_0123.XMP` 还在 `matched_nef`。选下面一种操作即可。

| 主菜单 | 这张照片的结果 |
| --- | --- |
| **2 · 只看计划** | 预览显示目标为 `4\`。仅查看统计和最多 20 组示例，不写文件。 |
| **3 · 按星级移动** | NEF 和已有 XMP 移到 `4\`，文件内容不变。 |
| **4 · 移动并同步** | 完成 3 的移动，再检查 NEF 和已有 XMP。需要写入的目标先集中备份，再同步评分和标签。已在 `4\` 的原片也会核对。 |
| **7 · 复制精选** | 最低星级选 4，格式选 `B`，复制 JPG、NEF 和已有 XMP 到新目录。原文件留在原处，无需先归类。 |

把这张 JPG 改为 5 星，保存后再选 **3**，原片就会从 `4\` 移到 `5\`。随后选 **6** 可把它移回 `4\`，JPG 里新保存的 5 星仍然保留。

## 安装

需要 Windows PowerShell 5.1 或 PowerShell 7，以及 [ExifTool](https://exiftool.org/)。BAT 入口使用 Windows PowerShell 5.1。脚本只在本机处理文件，不连接在线服务。主菜单默认使用尼康 NEF，其他 RAW 格式可用脚本指定。

1. [下载发行版](https://github.com/st-cx/raw-star-sorter/releases/latest) 中的工具包 ZIP（如 `raw-star-sorter-v1.2.0.zip`），完整解压。
2. 另行下载 Windows 版 ExifTool。把 `exiftool(-k).exe` 改名为 `exiftool.exe`，将完整的 `exiftool_files` 文件夹与它放在一起。

   ```text
   toolkit/
     00-选片工具.bat
     tools/exiftool/
       exiftool.exe
       exiftool_files/
   ```

   也可以把 ExifTool 加入 PATH，或给脚本传入 `-ExifToolPath 'D:\ExifTool\exiftool.exe'`。工具包不分发 ExifTool，详见[依赖说明](toolkit/tools/README.md)。
3. 把**整批照片的根目录**拖到 `toolkit/00-选片工具.bat`，或双击后选择该目录。不要只选 `matched_jpg` 子目录。

从 v1.0 升级时替换工具脚本，保留 `tools/exiftool` 和照片。主菜单已重新编号，独立 BAT 的编号和行为见[独立 BAT 编号](#独立-bat-编号)。

## 第一次选片

1. **先配对。** 散放的 NEF 和 JPG 用菜单 **1** 预览并确认。只扫描根目录这一层，按相同基本文件名配对，XMP 跟随 NEF。独立 JPG 默认留在根目录。已有 `matched_jpg` 和 `matched_nef` 可跳过此步。
2. **把星级保存到 JPG。** 在 Adobe 软件中给 `matched_jpg` 里的 JPG 打星。Lightroom Classic 用户需执行「元数据 → 将元数据保存到文件」。只保存在 Lightroom 目录里的评分无法读取。
3. **查星级与去向。** 选 **2** 看统计，想逐张核对就用 **5** 导出完整计划。找不到星级时先确认 JPG 确实已保存元数据，再检查原片文件名。
4. **按需执行。** 用 **3** 或 **4** 查看预览，输入 `Y` 执行，直接回车取消。选 **C** 可只读核对已归类照片的同步状态，另列待移动组数。

```text
照片批次/
  matched_jpg/       评分来源，归类时 JPG 保持原位
  matched_nef/       等待归类或跳过的 RAW 和 XMP
  unmatched_nef/     没有同名 JPG 的 RAW
  0/ ... 5/          按星级整理的 RAW 和 XMP
  .raw-star-sorter/  操作记录与集中备份，撤销时需要
```

菜单和控制台提示为中文。用 **8** 切换未评分策略，用 **9** 更换批次，用 **H** 查看帮助，按 **0** 退出。匹配只看文件名，不根据拍摄时间或画面猜测。

## 星级与清单

| JPG 内部元数据 | 处理 |
| --- | --- |
| 没有星级字段 | 菜单默认跳过。可选 `Zero` 归入 0 |
| 明确 `0` | 归入 `0`，与没有评分分开统计 |
| 整数 `1～5` | 归入对应数字文件夹 |
| 拒绝 `-1` | 跳过，不删除，也不撤回先前归类 |
| 非法星级、损坏 JPG、同名歧义或目标冲突 | 移动前停止 |

优先读取 `XMP-xmp:Rating`，缺失时读取 `IFD0:Rating`。只读取 JPG/JPEG 内部保存的星级，不读取 Lightroom 数据库、RAW 或外部 XMP 的评分。旗标、颜色标签不能代替星级。

菜单 **5** 会在批次目录新建计划 CSV，每张 JPG 一行，列出当前路径、计划去向和跳过原因。`Status` 的取值包括 `Planned` 待归类、`AlreadySorted` 已在正确目录、`UnratedSkipped` 未评分跳过、`Rejected` 拒绝、`MissingRaw` 缺 RAW。`RatingSource` 说明 Adobe XMP、EXIF 或未评分。CSV 记录的是**执行前计划**。执行后请另行检查结果。普通预览不写任何文件。显式导出清单时只新增 CSV，不覆盖已有文件。

## 撤销与中断

菜单 **6** 先预览最近一次星级归类，确认后还原文件位置。再次使用可继续撤销上一轮。程序会检查全部路径，原位置被占用、文件丢失或路径越界时停止，不覆盖文件。撤销过程中被中断，可以重试。

- 撤销仅恢复 **RAW/XMP 的位置**，保留当前内容和后来做过的编辑。
- 不撤回首次匹配分类、标签编辑或精选复制。新建的空星级文件夹会保留。
- 同步前的备份集中存入 `.raw-star-sorter/metadata-backups/first/原相对路径_original`，不跟随撤销移动。同一路径已有备份时保留首次内容，不再次复制。改变星级目录后可能形成新的路径备份。这不是每次同步的历史版本。
- 归类失败时尝试撤回当前照片组，此前完成的照片可通过撤销恢复。整个批次不是一次不可分割的事务。
- 不要编辑 `.raw-star-sorter` 操作记录。照片根目录改名或搬家后，旧记录不能直接自动撤销。
- 同一批次的新整理/撤销互斥。使用期间不要同时在其他软件中移动文件。拒绝通过目录链接、联接点或符号链接处理照片。

操作记录不是照片备份，重要原片仍应保留独立备份。

## 精选导出

菜单 **7** 选择最低星级（默认 4）、格式（`J` 仅 JPG、`R` 为 RAW+XMP、`B` 两者，默认 `B`），以及一个**尚不存在**的新目标文件夹。必须先创建目标的上级目录。先预览、确认后复制，不要求先完成星级归类。仅导出已经保存明确星级的照片。JPG 模式允许没有 RAW 的照片。

复制先写到独立临时目录，全部成功后才出现最终目录。失败时说明临时目录位置供检查和清理，源文件不变。该功能不转格式、不缩图、不加水印。

## 合并照片

**10 和 11 每次都会询问复制或移动。** 输入 `C` 复制，输入 `M` 移动原文件，回车默认复制。目标可以是本批次内的新文件夹或其他磁盘上的新目录。回车采用菜单给出的名称，也可输入新名称或完整路径。预览会列出数量、目标和文件示例。输入 `Y` 执行，回车取消。

- **10 按现有目录合并。** 回车默认选择 1–5 星，也可输入 `2-4` 或 `1,3,5`。只处理所选目录第一层的 JPG、JPEG、NEF 和 XMP。0 星、子目录、备份和 ExifTool 临时文件留在原处。例如选 `4,5` 会把这两个目录中的照片平铺在一起。要同时带上还在 `matched_jpg` 的 JPG，可用 11。
- **11 先选星级。** 回车选 `1-5`，也可填 `4,5` 或 `2-4`。工具从批次根目录、匹配目录和星级目录查找同名 JPG/NEF。只处理所选范围的配对。只要 JPG 或 NEF 已在未选的星级目录，整组就留在原位。JPG 明确评为 0 星的也会跳过。需要包含 0 星、未评分和拒绝标记的全部配对时，在星级提示处输入 `A`。
- **再选放置方式。** 假设只选了 4、5 星。选 **1** 会把这些配对平铺到新目录，选 **2** 则分别放进 `4`、`5`。两种方式都按 JPG 已保存的评分筛选。JPG 没有评分字段时，依次沿用 NEF、JPG 所在的星级目录，都没有则视为未评分。选 `A` 再选 **1** 只按文件名配对。选 `A` 再选 **2** 时，0 星、未评分和拒绝标记分别进入 `0`、`未评分`、`拒绝`。
- **XMP 随配对走。** 所选范围内优先带上 NEF 旁的同名 XMP，其他位置只有一份同名 XMP 时也会带上。未选星级目录里的 XMP 留在原位。预览显示纳入的对数、文件数和跳过数量。单独的 JPG 和 NEF 留在原位，候选配对存在同名歧义时会提示文件路径。
- **移动后的位置就是新目录。** 还要继续使用 3 或 4 给原批次改星时，选复制可以保留配对来源。跨盘移动会逐个核对 SHA-256 后释放源盘文件。若移动中断，从原批次重新进入 10 或 11，输入 `Y` 继续。目标目录尚未发布时也可输入 `R`，把已移动的文件放回原位。菜单 6 只撤销星级归类。

## 大批量扫描与同步核对

选 3 或 4 后，窗口会立即提示正在扫描。首次使用该批次时，ExifTool 读取每张 JPG 保存的星级。确认后使用刚显示的计划。同一菜单里连续使用 2、3、4、5 或 7 时，程序复核 JPG 目录，仍有效的整批评分直接复用。检测到目录内容有变化时重新读取，换批次或退出时清空内存。

预览后检测到来源或目标目录的文件改变，确认时会提示重新预览。遇到不提供文件变更通知的共享盘，确认时会重新读取操作所依赖的数据。菜单 4 的归类和标签同步使用同一份 JPG 评分，旧目录名不会盖过新评分。对于拒绝、缺少 RAW 和按策略跳过的未评分照片，程序不写入标签。预览先列出要移动的照片组数和候选同步文件数。确认后实际读取标签，分别显示已一致、待写、受阻的目标数，再显示备份进度和写入批次。首次为某个目标路径同步会复制完整原片，已有首次备份的路径会复用该副本。

### 为什么有时只需核对，有时需要写原片

当 JPG 的同步字段只有明确的 Adobe XMP 星级，工具分别检查支持的 RAW 和 XMP 里的星级、评分百分比。能完整确认两项一致的文件记为 `AlreadySynced`。任一项缺失或不符都需要处理，包括 0 星对应的百分比 0。目前对含颜色标签、关键字、多语言文字或其他无法完整比较的组合使用常规写入，以保留原有同步规则。C 中的“待写”也包括这些情况。

如需写入的目标带有 Windows 只读属性，或已有同名的 `_exiftool_tmp`，工具将该目标记为 `Blocked` 并保留现场。结果 CSV 的 `RawStatus`、`SidecarStatus` 可以分别看到 RAW 和侧车的结果。没有侧车记为 `Absent`。一张照片有多个目标时，可写的目标仍可完成。旧临时文件可能是未成功替换的完整输出，清理前应核对原片和首次备份。

## Bridge 中的空白 _original 文件

`DSC_1234.NEF_original` 是 ExifTool 修改元数据前保留的完整备份，占用约一份原片的空间。集中收纳会把备份移出照片目录，并保留恢复能力，不会释放磁盘空间。收纳后请刷新 Bridge。若递归查看子文件夹，需排除 `.raw-star-sorter`，或仅打开具体星级文件夹。

使用菜单 **B**，或将照片批次根目录拖到 `08-整理原文件备份.bat`。先检查数量、大小和跳过原因，再输入 `Y` 执行。

- 仅移动已知照片或 XMP 格式的 `_original` 文件。同目录必须存在对应现用文件。缺失对应文件、未知后缀和链接目录会保留或跳过。
- 首次备份进入 `metadata-backups/first`，后续同步直接复用。若同一备份位置已存在，额外副本保存到 `metadata-backups/imported/本次编号`，从不覆盖。
- 每次整理保存 `归档清单.csv`，记录原路径与新路径。移动失败时尝试撤回已完成的移动。异常断电时可按清单检查两处位置。
- 需要恢复内容时，先保留现用文件，再从备份目录复制相应文件到单独的恢复目录，去掉最后的 `_original` 后缀检查。不要直接覆盖现用照片。归类撤销只改变位置，不恢复元数据。

命令行预览：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\organize-backups.ps1 -Path 'D:\照片' -DryRun`。去掉 `-DryRun` 执行。

`star-folder-swap.ps1` 保留为旧式手工 JPG 文件夹流程的兼容脚本，不参与新主菜单。

## 独立 BAT 编号

**菜单 3 对应独立入口 03（预览）和 04（执行）。菜单 4 对应 05（预览）和 06（执行）。** 独立的 04、06 启动后直接执行。需要先看计划并按 Y 确认时，用主菜单。独立脚本每次启动都会重新读取 JPG。

| BAT 文件开头 | 功能 |
| --- | --- |
| 00 | 打开完整菜单，可拖入批次目录。 |
| 01 / 02 | 01 只创建 0 至 5 的文件夹，归类时也会按需创建。02 执行首次 NEF/JPG 匹配，默认回车开始、N 取消。 |
| 03 / 04 | 按 JPG 内部星级预览 / 移动 RAW 和已有 XMP。 |
| 05 / 06 | 预览归类与同步 / 实际归类、集中备份、写入标签并输出结果 CSV。 |
| 07 / 08 | 07 直接撤销最近一次星级归类。08 预览并收纳原位备份，输入 Y 执行。 |

主菜单默认跳过没有星级字段的 JPG。独立 03～06 为兼容旧批次，默认将这类照片归入 0。若要使用相同策略，可以传 `-UnratedAction Skip`。通过命令行调用 02～07 时，以 `-Path "D:\照片\本次拍摄"` 指定批次目录。省略时它们会处理脚本所在目录。

## PowerShell 用法

在 `toolkit/` 中按需选择命令。下列示例包含实际移动、写入和撤销操作，请先检查 `-DryRun` 预览，避免整段执行。

```powershell
# 预览及整理。直接脚本默认 Zero，菜单默认 Skip
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip -DryRun
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip

# 使用同一次读取的星级整理并同步，保留目标独有的字段，首次备份集中收纳
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip -SyncTags

# 完整计划。不移动照片，CSV 必须尚不存在
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -DryRun -ReportPath 'D:\Photos\plan.csv'

# 撤销预览及执行
.\undo-last-sort.ps1 -Path 'D:\Photos\Trip' -DryRun
.\undo-last-sort.ps1 -Path 'D:\Photos\Trip'

# 复制 4 星以上的 RAW、XMP、JPG
.\export-selected.ps1 -Path 'D:\Photos\Trip' -Destination 'D:\Photos\Selected' -MinRating 4 -Format Both

# 预览菜单 11 的 4、5 星配对，按星级分目录
.\merge-photos.ps1 -Path 'D:\Photos\Trip' -Mode Pairs -Stars '4,5' -Layout ByRating -DryRun
```

脚本支持 `-PassThru` 返回结果、`-Verbose` 显示更多详情。不指定 `-Path` 时，处理脚本所在目录。主菜单不指定目录时弹出选择框。执行策略受限时，可使用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1`，不改变系统设置。

命令行直接调用 `merge-photos.ps1 -Mode Pairs` 并省略 `-Stars` 时，沿用全部配对的行为。主菜单 11 的回车默认值为 1–5 星。

使用其他 RAW 格式时，首次匹配使用 `photo-sort.ps1 -SourceExt arw`。整理和导出使用 `-RawExt arw -RawSourceDir matched_arw`。菜单默认 NEF，其他格式使用脚本参数。

`-SidecarExt ''` 不处理侧车，联合同步时也不会写入 XMP。`-SyncTags` 仅接受 XMP 或关闭侧车。其他侧车扩展名可单独归类，但不能与联合同步一起使用。

## 标签同步的兼容选项

整理默认只移动。`-SyncTags` 才写标签。同步范围为星级、颜色标签、普通/层次关键字、标题、描述、作者、版权及 IPTC 关键字，不复制相机、曝光和 Camera Raw 调色设置。同步写入非事务操作，失败可能已经修改部分文件。检查结果 CSV 和备份后重试。

新统一入口默认保留源图中缺失字段对应的目标旧值、集中保存修改前副本，生成逐张结果 CSV。所有首次备份保存成功后才开始写标签。备份失败则停止写入。成功后保留原修改时间。CSV 的 `RawBackup` / `SidecarBackup` 列给出集中备份位置。

`sync-tags-to-nef.ps1` 作为高级兼容入口，默认清除缺失字段且不备份。可加 `-KeepMissingTags -CentralBackup` 使用集中备份。`-KeepBackup` 保留旧式的照片旁备份，两种备份选项不可同时使用。另有 `-SkipSidecars`、`-BatchSize`、`-RatingFromFolder`。**只有显式使用 `-RatingFromFolder` 才让旧文件夹名称决定星级。**

## 测试

```powershell
# 在源码仓库的 toolkit 目录中执行，需要 Python 和 Pillow。
python ..\tests\test_workflow.py --toolkit . --exiftool .\tools\exiftool\exiftool.exe
python ..\tests\test_workflow.py --toolkit . --shell pwsh.exe --exiftool .\tools\exiftool\exiftool.exe
```

测试生成临时 JPG、RAW 字节占位文件、TIFF/XMP 元数据样本，覆盖星级读取、改星、预览、冲突、文件占用、撤销/中断、路径边界、同步一致性、CSV、精选复制及菜单确认/取消。TIFF 写入验证不能代替所有相机型号的真实 RAW 写入验证。目录选择对话框由 Windows 提供，控制台流程以输入驱动测试。

## 许可证

[MIT](LICENSE)。ExifTool 保留自身许可证。本项目与 Adobe、尼康没有隶属关系。
