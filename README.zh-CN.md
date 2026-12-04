# RAW Star Sorter · RAW 星级归档工具

简体中文 · [English](README.md) · [下载最新版](https://github.com/st-cx/raw-star-sorter/releases/latest)

## 选片工作台

双击 `选片工作台.exe` 打开拍摄目录。按 G 看缩略图总览，双击进入单张。P 保留、X 淘汰并前进，0–5 打星，Ctrl+Z 撤销标记。「工具 → 初筛流程设置」可切换鸟类摄影、通用摄影、快速质检，或单独调整分析项。「导出与归类」会先列出将复制或移动的文件，确认后再执行。照片和推理都留在本机。[工作台使用说明](studio/使用说明.md) · [从源码构建](studio/BUILD.md)

## 经典配对与星级工具

在 Adobe Bridge、Lightroom 或 Camera Raw 里给照片打星，再用本工具把 NEF 和已有的 XMP 移到 `0` 至 `5` 星级文件夹。操作在 Windows 本机完成。主菜单面向尼康 NEF，其他 RAW 扩展名可通过脚本参数指定。

## 从哪里开始

双击 `00-选片工具.bat` 选择整批照片所在的文件夹，也可以把批次目录拖到 BAT 上。

| 你现在要做什么 | 入口 | 接下来的操作 |
| --- | --- | --- |
| 刚导入同名 JPG 和 NEF，准备打星 | **1 准备评级** | 预览配对，输入 `Y` 分到 `matched_jpg` 和 `matched_nef`。在 `matched_jpg` 里给 JPG 打星并保存。 |
| 已经打好星，想把原片分到星级目录 | **2 按星级整理** | 先看各星级数量和移动示例。按 `Y` 移动，直接回车返回。只拍 NEF 可以从这里开始。 |
| 想收集几个星级、把 JPG 与原片放一起，或复制精选 | **3 合并与导出** | 选择按现有目录合并、按同名配对合并，或按最低星级复制。 |

**保存评分后再整理。** Lightroom Classic 可在“元数据”菜单选择“将元数据保存到文件”。只有 NEF 时直接给 NEF 打星。同一批有 JPG 配对和单独 NEF 时，可以一次整理两种照片。

### 在同一份预览里决定怎么整理

- **Y 移动**。把符合条件的 RAW 和已有同名 XMP 一起移到对应星级目录。JPG 留在 `matched_jpg`。例如给 `DSC_0123.JPG` 打 4 星，预览会列出 `4\DSC_0123.NEF`。
- **S 同步配对 JPG 标签**。有可同步的配对时才显示。核对提示后输入 `Y`，工具先完成归类，再核对星级、颜色和关键字等字段，集中备份需要写入的目标。已经在正确目录的配对也能同步。
- **C 保存完整清单**。把当前预览的 CSV 保存到批次目录后返回主菜单。只想查看时直接回车。
- **未配对 NEF**。工具检查根目录、`matched_nef`、`unmatched_nef` 和数字星级目录。先读同名 XMP 里明确保存的评分，再读 NEF 自身。已有同名 XMP 随片移动，明确 0 星进 `0`，未评分默认留在原处，拒绝标记跳过。根目录还有同名 JPG 待配对时，预览会提示先用 **1**。

## 合并与导出

| 在主菜单选 3 后 | 照片来源 | 目标 |
| --- | --- | --- |
| **1 合并星级文件夹** | 所选星级目录第一层的 JPG、JPEG、NEF 和 XMP | 平铺到一个新目录。回车选 1–5 星，也可填 `2-4` 或 `1,3,5`。 |
| **2 合并同名 JPG 和 NEF** | 从批次根目录、匹配目录和星级目录找同名配对，带上已有 XMP | 先选星级，再选 `1` 全部放一起或 `2` 按星级分文件夹。默认 1–5 星，0 星留在原位。 |
| **3 按最低星级复制精选** | 已保存评分的照片，可选 JPG、RAW 和已有 XMP、或两者 | 复制到指定的新目录。最低星级默认 4，可在分星级移动之前使用。 |

两种合并每次都能选 `C` 复制或 `M` 移动，回车默认复制。再选新目标目录，核对数量后输入 `Y`。两种合并都接受批次内的新目录或其他磁盘上的新路径。

配对合并的两种布局使用同一批照片。JPG 或 NEF 已在未选星级目录时整组留在原位。其余配对按 JPG 已保存的评分筛选，评分缺失时依次参考 NEF、JPG 所在的数字目录。已有 XMP 优先取 NEF 旁的同名文件，其次是范围内唯一的同名 XMP。单独的 NEF 可从首页 **2** 按自身评分整理，或用 **3 → 3** 复制精选。

若要包含 0 星、未评分和拒绝片，在配对合并的星级提示输入 `A`。全部平铺时只按文件名配对，按星级分目录时分别使用 `0`、`未评分`、`拒绝`。跨盘移动会核对 SHA-256。移动中断后，从同一批次进入 **3 → 1** 或 **3 → 2**，输入 `Y` 继续，目标尚未发布时可选 `R` 撤回。

## 工具与设置

首页按 **T** 打开工具，按 **0** 退出。子菜单的 **0** 返回首页。

| 工具 | 用途 |
| --- | --- |
| **T → 1** | 预览并撤销最近一次星级移动，恢复文件位置。照片中的标签编辑会保留。 |
| **T → 2** | 只读核对已归类配对的标签，显示已一致、待写和受阻的数量。 |
| **T → 3** | 预览并集中收纳照片旁已有的 `_original` 备份。 |
| **T → 4** | 将未评分照片设为留在原处或归入 0 星，对当前窗口生效。 |
| **T → 5 / H** | 5 更换照片批次，H 显示简明使用说明。 |

## 处理两千张以上照片

首页不读取评级。选 **2** 后才开始扫描，列出各星级数量和最多 20 组移动示例。移动和可选的标签同步使用刚展示的计划。同一菜单会复用仍有效的评分。预览后来源或目标发生变化时会要求重新预览，不能提供文件变更通知的共享盘会在确认时复核。换批次或退出时清空缓存。

同步时，若 JPG 只有明确的 Adobe XMP 星级，工具分别核对 RAW 与已有 XMP 的星级及评分百分比。两项一致时跳过该目标。其他标签或无法完整比较的组合会进入常规写入。第一次备份会复制完整原片，耗时取决于原片大小和磁盘速度。只读目标或已有同名 `_exiftool_tmp` 的目标记为 `Blocked`。每张照片的结果 CSV 分别记录 `RawStatus` 和 `SidecarStatus`，缺少侧车时为 `Absent`。

## 独立 BAT 编号

独立 **03 / 04** 预览或执行星级移动，**05 / 06** 预览或执行归类及标签同步。04、06 启动后直接执行。需要查看计划再确认时，请从 **00 → 2** 进入。

| BAT 文件开头 | 功能 |
| --- | --- |
| 00 | 打开完整菜单，可拖入批次目录。 |
| 01 / 02 | 01 只创建 0 至 5 的文件夹，归类时也会按需创建。02 执行首次 NEF/JPG 匹配，默认回车开始、N 取消。 |
| 03 / 04 | 按保存的星级预览 / 移动 RAW 和已有 XMP，支持纯 RAW 批次。 |
| 05 / 06 | 预览归类与同步 / 实际归类、集中备份、写入标签并输出结果 CSV。 |
| 07 / 08 | 07 直接撤销最近一次星级归类。08 预览并收纳原位备份，输入 Y 执行。 |

主菜单默认跳过未评分照片。独立 03～06 默认跳过未评分的未配对 RAW，未评分的配对 JPG 仍归入 0 星。可传 `-UnratedAction Skip` 跳过全部未评分照片。通过命令行调用 02～07 时，以 `-Path "D:\照片\本次拍摄"` 指定批次目录。省略时它们会处理脚本所在目录。

## 安装

需要 Windows PowerShell 5.1 或 7，以及 [ExifTool](https://exiftool.org/)。BAT 入口使用 Windows PowerShell 5.1。

1. [下载发行版 ZIP](https://github.com/st-cx/raw-star-sorter/releases/latest)，解压整个文件夹。
2. 下载 Windows 版 ExifTool，把 `exiftool(-k).exe` 改名为 `exiftool.exe`，保留完整的 `exiftool_files`，放置如下：

   ```text

   toolkit/
     00-选片工具.bat
     tools/exiftool/
       exiftool.exe
       exiftool_files/
   ```

   也可安装到 PATH，或为脚本指定 `-ExifToolPath 'D:\ExifTool\exiftool.exe'`。本仓库不分发 ExifTool，详见[依赖说明](toolkit/tools/README.md)。
3. 双击 `toolkit/00-选片工具.bat` 选择**照片批次根目录**。也可以将该目录拖到 BAT 上。

已有 v1.0 用户：用新版 `toolkit` 中的脚本更新原工具目录，保留 `tools/exiftool` 和照片；主菜单编号已重新安排。旧编号的独立 BAT 仍可用，05/06 现在预览或执行“归类并同步”，07 用于撤销。

## 目录结构

```text
照片批次/
  matched_jpg/       打星的 JPG，按星级整理时从这里读取
  matched_nef/       待整理或跳过的 RAW/XMP
  unmatched_nef/     没有对应 JPG 的 RAW
  0/ ... 5/         按星级整理的 RAW/XMP
  .raw-star-sorter/  本批次操作记录（保留它才能撤销）
```

菜单及控制台提示为中文。匹配依赖相同基本文件名，不按拍摄时间或图像内容猜测。

## 星级与清单

| JPG 内部元数据 | 处理 |
| --- | --- |
| 没有星级字段 | 菜单默认跳过；可选 `Zero` 归入 0 |
| 明确 `0` | 归入 `0`，与没有评分分开统计 |
| 整数 `1～5` | 归入对应数字文件夹 |
| 拒绝 `-1` | 跳过，不删除，也不撤回先前归类 |
| 非法星级、损坏 JPG、同名歧义或目标冲突 | 移动前停止 |

匹配 JPG 内优先读 `XMP-xmp:Rating`，其次 `IFD0:Rating`。未配对 RAW 先读同名 XMP 的评分，再按相同顺序读取 RAW 内嵌字段。星级须保存到本地文件才能用于归类。

CSV 中的 `Status`：`Planned` 待归类、`AlreadySorted` 已在正确目录、`UnratedSkipped` 未评分跳过、`Rejected` 拒绝、`MissingRaw` 缺 RAW。`RatingSource` 说明 Adobe XMP、EXIF 或未评分。CSV 是**执行前计划**；不是每次移动的完成凭证。普通预览不写任何文件；显式导出清单时只新增 CSV，不覆盖已有文件。

## 撤销与中断

**T → 1** 撤销最近一次尚未撤销的星级归类；再次使用可继续撤销上一轮。先检查全部路径，原位置被占用、文件丢失或路径越界时停止，不覆盖文件。撤销过程中被中断，可以重试。

- 撤销仅恢复 **RAW/XMP 的位置**，保留当前内容和后来做过的编辑。
- 不撤回首次匹配分类、标签编辑或精选复制；新建的空星级文件夹会保留。
- 同步前的备份集中存入 `.raw-star-sorter/metadata-backups/first/原相对路径_original`，不跟随撤销移动。同一路径已有备份时保留首次内容，不再次复制；改变星级目录后可能形成新的路径备份。这不是每次同步的历史版本。
- 归类失败时尝试撤回当前照片组，此前完成的照片可通过撤销恢复；整个批次不是一次不可分割的事务。
- 不要编辑 `.raw-star-sorter` 操作记录。照片根目录改名或搬家后，旧记录不能直接自动撤销。
- 同一批次的新整理/撤销互斥；使用期间不要同时在其他软件中移动文件。拒绝通过目录链接、联接点或符号链接处理照片。

操作记录不是照片备份，重要原片仍应保留独立备份。

## 精选导出

**3 → 3** 选择最低星级（默认 4）、JPG / RAW+XMP / 两者，以及一个**尚不存在**的新目标文件夹。必须先创建目标的上级目录。先预览、确认后复制，不要求先完成星级归类。仅导出已经保存明确星级的照片；JPG 模式允许没有 RAW 的照片。

复制先写到独立临时目录，全部成功后才出现最终目录。失败时说明临时目录位置供检查和清理，源文件不变。该功能不转格式、不缩图、不加水印。

## PowerShell 用法

在本工具目录中运行：

```powershell
# 预览及整理；直接脚本默认 Zero，菜单默认 Skip
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip -DryRun
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip

# 使用同一次读取的星级整理并同步，保留目标独有的字段，首次备份集中收纳
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -UnratedAction Skip -SyncTags

# 完整计划；不移动照片，CSV 必须尚不存在
.\sort-by-rating.ps1 -Path 'D:\Photos\Trip' -DryRun -ReportPath 'D:\Photos\plan.csv'

# 撤销预览及执行
.\undo-last-sort.ps1 -Path 'D:\Photos\Trip' -DryRun
.\undo-last-sort.ps1 -Path 'D:\Photos\Trip'

# 复制 4 星以上的 RAW、XMP、JPG
.\export-selected.ps1 -Path 'D:\Photos\Trip' -Destination 'D:\Photos\精选' -MinRating 4 -Format Both

# 预览 4、5 星的同名 JPG/NEF 配对，按星级分目录
.\merge-photos.ps1 -Path 'D:\Photos\Trip' -Mode Pairs -Stars '4,5' -Layout ByRating -DryRun
```

脚本支持 `-PassThru` 返回结果、`-Verbose` 显示更多详情。不指定 `-Path` 时，处理脚本所在目录；主菜单不指定目录时弹出选择框。执行策略受限时，可使用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1`，不改变系统设置。

命令行直接调用 `merge-photos.ps1 -Mode Pairs` 并省略 `-Stars` 时，沿用全部配对的行为。通过菜单 **3 → 2** 时，回车默认选 1–5 星。

其他 RAW：首次匹配使用 `photo-sort.ps1 -SourceExt arw`；整理和导出使用 `-RawExt arw -RawSourceDir matched_arw`。菜单默认 NEF，其他格式使用脚本参数。

`-SidecarExt ''` 不处理侧车，联合同步时也不会写入 XMP。`-SyncTags` 仅接受 XMP 或关闭侧车；其他侧车扩展名可单独归类，但不能与联合同步一起使用。

## 标签同步的兼容选项

整理默认只移动；`-SyncTags` 才写标签。同步范围为星级、颜色标签、普通/层次关键字、标题、描述、作者、版权及 IPTC 关键字，不复制相机、曝光和 Camera Raw 调色设置。同步写入非事务操作，失败可能已经修改部分文件；检查结果 CSV 和备份后重试。

新统一入口默认保留源图中缺失字段对应的目标旧值、集中保存修改前副本，生成逐张结果 CSV。所有首次备份保存成功后才开始写标签；备份失败则停止写入。成功后保留原修改时间。CSV 的 `RawBackup` / `SidecarBackup` 列给出集中备份位置。

`sync-tags-to-nef.ps1` 作为高级兼容入口仍保留旧默认：缺失字段清除、无备份。可加 `-KeepMissingTags -CentralBackup` 使用集中备份；`-KeepBackup` 保留旧式的照片旁备份，两种备份选项不可同时使用。另有 `-SkipSidecars`、`-BatchSize`、`-RatingFromFolder`。**只有显式使用 `-RatingFromFolder` 才让旧文件夹名称决定星级。**

## Bridge 中的空白 _original 文件

`DSC_1234.NEF_original` 是 ExifTool 修改元数据前保留的完整文件，不是新的照片格式。它会占用约一份原片的空间。集中收纳可以让普通照片目录恢复整洁，同时保留恢复能力；它不会释放磁盘空间。Bridge 若使用递归查看子文件夹，需排除 `.raw-star-sorter`，或仅打开具体星级文件夹。

使用 **T → 3**，或将照片批次根目录拖到 `08-整理原文件备份.bat`。先检查数量、大小和跳过原因，再输入 Y：

- 仅移动已知照片或 XMP 格式的 `_original` 文件；同目录必须存在对应现用文件。缺失对应文件、未知后缀和链接目录会保留或跳过。
- 首次备份进入 `metadata-backups/first`，后续同步直接复用。若同一备份位置已存在，额外副本保存到 `metadata-backups/imported/本次编号`，从不覆盖。
- 每次整理保存 `归档清单.csv`，记录原路径与新路径。移动失败时尝试撤回已完成的移动；异常断电时可按清单检查两处位置。
- 需要恢复内容时，先保留现用文件，再从备份目录复制相应文件到单独的恢复目录，去掉最后的 `_original` 后缀检查。不要直接覆盖现用照片。归类撤销只改变位置，不恢复元数据。

命令行预览：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\organize-backups.ps1 -Path 'D:\照片' -DryRun`。去掉 `-DryRun` 执行。

`star-folder-swap.ps1` 保留为旧式手工 JPG 文件夹流程的兼容脚本，不参与新主菜单。

## 测试

```powershell
# 在本机工具目录中运行。测试使用 Python 和 Pillow。
python ..\tests\test_workflow.py --toolkit . --exiftool .\tools\exiftool\exiftool.exe
python ..\tests\test_workflow.py --toolkit . --shell pwsh.exe --exiftool .\tools\exiftool\exiftool.exe
```

测试生成临时 JPG、RAW 字节占位文件、TIFF/XMP 元数据样本，覆盖星级读取、改星、预览、冲突、文件占用、撤销/中断、路径边界、同步一致性、CSV、精选复制及菜单确认/取消。TIFF 写入验证不能代替所有相机型号的真实 RAW 写入验证。目录选择对话框由 Windows 提供，控制台流程以输入驱动测试。

## 许可证

[MIT](LICENSE)。ExifTool 保留自身许可证。本项目与 Adobe、尼康没有隶属关系。
