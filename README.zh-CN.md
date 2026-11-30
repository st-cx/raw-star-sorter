# RAW Star Sorter · RAW 星级归档工具

简体中文 · [English](README.md) · [下载最新版](https://github.com/st-cx/raw-star-sorter/releases/latest)

在 Adobe Bridge、Lightroom 或 Camera Raw 中给 JPG 打星，将对应 RAW 和 XMP 自动整理到 `0～5` 星级文件夹。按星级归类时 JPG 留在原处，改星后可以重新整理。需要把照片放在一起时，可从菜单 10 或 11 选择复制或移动。

Windows 本地工具；默认尼康 NEF，支持指定其他 RAW 扩展名。照片不会上传，脚本不连接在线服务。

## 在本机开始选片

把**整批照片所在的文件夹**拖到 `00-选片工具.bat`，或双击这个入口再选目录。照片还混在一起时先选 **1**。已经有 `matched_jpg` 和 `matched_nef` 时，直接在 Bridge 里给 `matched_jpg` 中的 JPG 打星并保存。Lightroom Classic 需要执行“元数据 → 将元数据保存到文件”。

| 你的目的 | 主菜单 | 确认后发生什么 |
| --- | --- | --- |
| 把对应原片分到星级目录 | **3** | 读取 JPG 里保存的星级，把同名 RAW 和已有 XMP 移到 `0` 至 `5`，保留文件内容。 |
| 在打开 RAW 时也能看到 JPG 的星级、颜色和关键字 | **4** | 包含 3 的归类，再核对 RAW 与已有 XMP。纯评分照片已一致的目标会跳过。需要写入的目标先集中备份，再同步标签。 |
| 查上一轮同步是否还有待处理的照片 | **C** | 只读核对已归类的 RAW 和已有 XMP，显示已一致、待写、受阻数量。另行列出尚待移动的照片组数。 |
| 只想看这次会动哪些原片 | **2** | 显示星级统计、待移动数量和最多 20 组移动示例。要看完整清单可选 **5**。 |
| 从整批照片中交付四星、五星成片 | **7** | 最低星级选 4，格式选 J、R 或 B，把 JPG、RAW+XMP 或两者复制到新文件夹。 |
| 把几个星级文件夹汇总成一个 | **10** | 回车选 1–5 星，也可输入 `2-4` 或 `1,3,5`。把所选目录里的 JPG、JPEG、NEF 和 XMP 平铺到一个新文件夹。 |
| 只把所选星级的同名 JPG 和 NEF 放在一起 | **11** | 先选星级（回车为 **1–5 星**），再选 **1** 全部放一起或 **2** 按星级分目录。两种布局使用同一批 JPG、NEF 和随行的 XMP。 |

**3 和 4 各自带预览，选其中一个就够了。** 核对后输入 `Y` 执行，直接回车取消。例如给 `matched_jpg\DSC_0123.JPG` 打 4 星后，选 3 会把同名 NEF 和已有 XMP 移到 `4\`，JPG 留在 `matched_jpg\`。选 4 还会将评分和标签写入那份 NEF 和已有 XMP。要还原移动前的位置可选 **6**。

## 合并照片

**10 和 11 每次都会询问复制或移动。** 输入 `C` 复制，输入 `M` 移动原文件，回车默认复制。目标可以是本批次内的新文件夹或其他磁盘上的新目录。回车采用菜单给出的名称，也可输入新名称或完整路径。预览会列出数量、目标和文件示例。输入 `Y` 执行，回车取消。

- **10 按现有目录合并。** 只处理所选 1–5 星目录的第一层。0 星、子目录、备份和 ExifTool 临时文件留在原处。例如选 `4,5` 会把这两个目录中的照片平铺在一起。要同时带上还在 `matched_jpg` 的 JPG，可用 11。
- **11 先选星级。** 回车选 `1-5`，也可填 `4,5` 或 `2-4`。工具从批次根目录、匹配目录和星级目录查找同名 JPG/NEF。只处理所选范围的配对。只要 JPG 或 NEF 已在未选的星级目录，整组就留在原位。JPG 明确评为 0 星的也会跳过。需要包含 0 星、未评分和拒绝标记的全部配对时，在星级提示处输入 `A`。
- **再选放置方式。** 假设只选了 4、5 星。选 **1** 会把这些配对平铺到新目录，选 **2** 则分别放进 `4`、`5`。两种方式都按 JPG 已保存的评分筛选。JPG 没有评分字段时，依次沿用 NEF、JPG 所在的星级目录，都没有则视为未评分。选 `A` 再选 **1** 只按文件名配对。选 `A` 再选 **2** 时，0 星、未评分和拒绝标记分别进入 `0`、`未评分`、`拒绝`。
- **XMP 随配对走。** 所选范围内优先带上 NEF 旁的同名 XMP，其他位置只有一份同名 XMP 时也会带上。未选星级目录里的 XMP 留在原位。预览显示纳入的对数、文件数和跳过数量。单独的 JPG 和 NEF 留在原位，候选配对存在同名歧义时会提示文件路径。
- **移动后的位置就是新目录。** 还要继续使用 3 或 4 给原批次改星时，选复制可以保留配对来源。跨盘移动会逐个核对 SHA-256 后释放源盘文件。若移动中断，从原批次重新进入 10 或 11，输入 `Y` 继续。目标目录尚未发布时也可输入 `R`，把已移动的文件放回原位。菜单 6 只撤销星级归类。

## 处理两千张以上照片

选 3 或 4 后，窗口会立即提示正在扫描。首次使用该批次时，ExifTool 读取每张 JPG 保存的星级。确认后使用刚显示的计划。同一菜单里连续使用 2、3、4、5 或 7 时，程序复核 JPG 目录，仍有效的整批评分直接复用。检测到目录内容有变化时重新读取，换批次或退出时清空内存。

预览后检测到来源或目标目录的文件改变，确认时会提示重新预览。遇到不提供文件变更通知的共享盘，确认时会重新读取操作所依赖的数据。选 4 先列出要移动的照片组数和候选同步文件数。确认后实际读取标签，分别显示已一致、待写、受阻的目标数，再显示备份进度和写入批次。首次为某个目标路径同步会复制完整原片，已有首次备份的路径会复用该副本。

### 为什么有时只需核对，有时需要写原片

当 JPG 的同步字段只有明确的 Adobe XMP 星级，工具分别检查支持的 RAW 和 XMP 里的星级、评分百分比。能完整确认两项一致的文件记为 `AlreadySynced`。任一项缺失或不符都需要处理，包括 0 星对应的百分比 0。目前对含颜色标签、关键字、多语言文字或其他无法完整比较的组合使用常规写入，以保留原有同步规则。C 中的“待写”也包括这些情况。

如需写入的目标带有 Windows 只读属性，或已有同名的 `_exiftool_tmp`，工具将该目标记为 `Blocked` 并保留现场。结果 CSV 的 `RawStatus`、`SidecarStatus` 可以分别看到 RAW 和侧车的结果。没有侧车记为 `Absent`。一张照片有多个目标时，可写的目标仍可完成。旧临时文件可能是未成功替换的完整输出，清理前应核对原片和首次备份。

## 选择其他操作

| 菜单 | 用途 |
| --- | --- |
| **1** | 在批次根目录按基本文件名配对。配对的 NEF、JPG 进入 `matched_nef`、`matched_jpg`，XMP 跟随 NEF。没有 JPG 的 NEF 进入 `unmatched_nef`，单独的 JPG 默认留在根目录。 |
| **5** | 在批次目录新建完整计划 CSV。每张 JPG 一行，包含星级来源、当前路径、计划目录和跳过原因。 |
| **6** | 预览并撤销最近一次星级归类，把 RAW/XMP 放回原位。已经写进去的标签和后来对照片的编辑会保留。 |
| **8 / 9** | 8 在“跳过未打星照片”和“将未打星照片归入 0 星”之间切换。9 更换照片批次。 |
| **B / H / 0** | B 预览并集中收纳照片旁已有的 `_original` 备份。H 在窗口内查看操作说明。0 退出。 |

## 独立 BAT 编号

**菜单 3 对应独立入口 03（预览）和 04（执行）。菜单 4 对应 05（预览）和 06（执行）。** 独立的 04、06 启动后直接执行；需要先看计划并按 Y 确认时，用主菜单。独立脚本每次启动都会重新读取 JPG。

| BAT 文件开头 | 功能 |
| --- | --- |
| 00 | 打开完整菜单，可拖入批次目录。 |
| 01 / 02 | 01 只创建 0 至 5 的文件夹，归类时也会按需创建。02 执行首次 NEF/JPG 匹配，默认回车开始、N 取消。 |
| 03 / 04 | 按 JPG 内部星级预览 / 移动 RAW 和已有 XMP。 |
| 05 / 06 | 预览归类与同步 / 实际归类、集中备份、写入标签并输出结果 CSV。 |
| 07 / 08 | 07 直接撤销最近一次星级归类。08 预览并收纳原位备份，输入 Y 执行。 |

主菜单默认跳过没有星级字段的 JPG。独立 03～06 为兼容旧批次，默认将这类照片归入 0。若要使用相同策略，可以传 `-UnratedAction Skip`。通过命令行调用 02～07 时，以 `-Path "D:\照片\本次拍摄"` 指定批次目录。省略时它们会处理脚本所在目录。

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
  matched_jpg/       打星的 JPG，菜单 3 和 4 从这里读取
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

优先读取 `XMP-xmp:Rating`，缺失时读取 `IFD0:Rating`。只读取 JPG/JPEG 内部保存的星级，不读取 Lightroom 数据库、RAW 或外部 XMP 的评分。旗标、颜色标签不能代替星级。

CSV 中的 `Status`：`Planned` 待归类、`AlreadySorted` 已在正确目录、`UnratedSkipped` 未评分跳过、`Rejected` 拒绝、`MissingRaw` 缺 RAW。`RatingSource` 说明 Adobe XMP、EXIF 或未评分。CSV 是**执行前计划**；不是每次移动的完成凭证。普通预览不写任何文件；显式导出清单时只新增 CSV，不覆盖已有文件。

## 撤销与中断

菜单 **6** 撤销最近一次尚未撤销的星级归类；再次使用可继续撤销上一轮。先检查全部路径，原位置被占用、文件丢失或路径越界时停止，不覆盖文件。撤销过程中被中断，可以重试。

- 撤销仅恢复 **RAW/XMP 的位置**，保留当前内容和后来做过的编辑。
- 不撤回首次匹配分类、标签编辑或精选复制；新建的空星级文件夹会保留。
- 同步前的备份集中存入 `.raw-star-sorter/metadata-backups/first/原相对路径_original`，不跟随撤销移动。同一路径已有备份时保留首次内容，不再次复制；改变星级目录后可能形成新的路径备份。这不是每次同步的历史版本。
- 归类失败时尝试撤回当前照片组，此前完成的照片可通过撤销恢复；整个批次不是一次不可分割的事务。
- 不要编辑 `.raw-star-sorter` 操作记录。照片根目录改名或搬家后，旧记录不能直接自动撤销。
- 同一批次的新整理/撤销互斥；使用期间不要同时在其他软件中移动文件。拒绝通过目录链接、联接点或符号链接处理照片。

操作记录不是照片备份，重要原片仍应保留独立备份。

## 精选导出

菜单 **7** 选择最低星级（默认 4）、JPG / RAW+XMP / 两者，以及一个**尚不存在**的新目标文件夹。必须先创建目标的上级目录。先预览、确认后复制，不要求先完成星级归类。仅导出已经保存明确星级的照片；JPG 模式允许没有 RAW 的照片。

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

# 预览菜单 11 的 4、5 星配对，按星级分目录
.\merge-photos.ps1 -Path 'D:\Photos\Trip' -Mode Pairs -Stars '4,5' -Layout ByRating -DryRun
```

脚本支持 `-PassThru` 返回结果、`-Verbose` 显示更多详情。不指定 `-Path` 时，处理脚本所在目录；主菜单不指定目录时弹出选择框。执行策略受限时，可使用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1`，不改变系统设置。

命令行直接调用 `merge-photos.ps1 -Mode Pairs` 并省略 `-Stars` 时，沿用全部配对的行为。主菜单 11 的回车默认值为 1–5 星。

其他 RAW：首次匹配使用 `photo-sort.ps1 -SourceExt arw`；整理和导出使用 `-RawExt arw -RawSourceDir matched_arw`。菜单默认 NEF，其他格式使用脚本参数。

`-SidecarExt ''` 不处理侧车，联合同步时也不会写入 XMP。`-SyncTags` 仅接受 XMP 或关闭侧车；其他侧车扩展名可单独归类，但不能与联合同步一起使用。

## 标签同步的兼容选项

整理默认只移动；`-SyncTags` 才写标签。同步范围为星级、颜色标签、普通/层次关键字、标题、描述、作者、版权及 IPTC 关键字，不复制相机、曝光和 Camera Raw 调色设置。同步写入非事务操作，失败可能已经修改部分文件；检查结果 CSV 和备份后重试。

新统一入口默认保留源图中缺失字段对应的目标旧值、集中保存修改前副本，生成逐张结果 CSV。所有首次备份保存成功后才开始写标签；备份失败则停止写入。成功后保留原修改时间。CSV 的 `RawBackup` / `SidecarBackup` 列给出集中备份位置。

`sync-tags-to-nef.ps1` 作为高级兼容入口仍保留旧默认：缺失字段清除、无备份。可加 `-KeepMissingTags -CentralBackup` 使用集中备份；`-KeepBackup` 保留旧式的照片旁备份，两种备份选项不可同时使用。另有 `-SkipSidecars`、`-BatchSize`、`-RatingFromFolder`。**只有显式使用 `-RatingFromFolder` 才让旧文件夹名称决定星级。**

## Bridge 中的空白 _original 文件

`DSC_1234.NEF_original` 是 ExifTool 修改元数据前保留的完整文件，不是新的照片格式。它会占用约一份原片的空间。集中收纳可以让普通照片目录恢复整洁，同时保留恢复能力；它不会释放磁盘空间。Bridge 若使用递归查看子文件夹，需排除 `.raw-star-sorter`，或仅打开具体星级文件夹。

使用菜单 **B**，或将照片批次根目录拖到 `08-整理原文件备份.bat`。先检查数量、大小和跳过原因，再输入 Y：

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
