# SAI2 汉化文本开源库

> 📢 文本基于英文与日文原版逐行对比翻译，并进行了纯人工矫正润色。
> 📝 本文档排版暂由 AI 辅助起草，后续逐步完善。

---

## 🤝 如何协助校对（面向普通用户放在最前）

发现软件内翻译有误或不够地道，请点击上方 **[Issues] → [New Issue]**，选择“翻译纠错/优化”。

**提 Issue 请尽量包含：**

1. **软件界面截图**（必须）。
2. **该功能在哪个菜单/面板下**（如：画笔设置 → 混色 → 水分量）。
3. **你建议改成什么**。

> 软件内同一个词在不同界面的意思可能完全不同，没有截图和位置说明很难定位。信息不足时我会先请求补充，感谢理解。

---

## ⚠️ 重要声明

- 本仓库仅包含**纯文本翻译词库**与**自动化脚本**，**不提供任何现成的汉化 EXE 成品**。
- **普通用户不需要安装 Python，也不需要部署脚本**：可以等成品包，或直接提 Issue 提交词条纠错。
- 使用脚本需要本机安装 Python，仅面向有基础的用户和分发者。

---

## 👥 本项目适合谁

### 1. 头部分发者 / 有基础的用户

适合做汉化整合、批量校对、分发打包的作者。
可使用本仓库的词库与脚本，配合根目录的两个批处理（`1_extract.bat`、`2_build.bat`）生成对应版本，用于非商业汉化项目。

### 2. 普通用户 / 不会 Python 的用户

**不需要部署，不需要会编程。**<br>
没有安装python可以从 Releases 下载到的是 `sai2_patch-windows.zip`，运行`sai2_patch.exe`工具自动选用 `mappings\` 中日期最新的词库。<br>
你能做的最有帮助的事：在软件内截图，指出哪句翻译不对，并通过 Issue 提交建议译文。<br>
成品包请关注后续发布；本仓库不直接提供 EXE 成品。

---

## 📖 关于本项目

这是由个人业余时间整理的 SAI2 英文界面全量翻译词库。

为确保术语符合绘画习惯，翻译底稿并非直接机翻，而是**结合英文界面与日文原版交叉比对，并逐行人工矫正润色**，力求原汁原味。

底层方案采用纯静态替换逻辑，解决“同词多义”问题。生成程序无额外运行库依赖。

> 📌 **版本对应说明**：SAI2 每次官方更新，内部字符串地址都会变动。`mappings/` 内的词库以 `en_cn_map_fixed_<8位日期>.txt` 命名，**日期越大越新**。

---

## 🚀 快速上手：两段式汉化流程

整个汉化分两段执行：**第一段提取英文并校正地址** → **人工定稿词库** → **第二段打包并注入图标**。

两段各自独立运行，靠 `work\en_cn_corrected.txt` 衔接：第一段产出它，中间由你手工修改，第二段读取它。

### 前置条件

- Windows 系统。
- 已安装 Python 3，且命令行能直接执行 `python`（安装时勾选“Add Python to PATH”）。
- 准备好**与词库版本对应的原版 SAI2 程序**，放到 `input_exe\sai2.exe`。

### 目录约定

| 路径 | 作用 |
|---|---|
| `input_exe\` | 唯一输入：放原版程序 `input_exe\sai2.exe`（只读） |
| `work\` | 全部中间产物与日志 |
| `mappings\` | 翻译词库（只读） |
| `scripts\` | 静态替换与图标注入脚本，及 `scripts\图标\` 下的三个 ico |
| `Output_exe\` | 最终成品出口 |

> 全新克隆下来的仓库**不含** `input_exe\`、`work\`、`Output_exe\`：git 不记录空目录。两个批处理会自动把它们建好——`1_extract.bat` 创建 `input_exe\`、`work\`、`Output_exe\`，`2_build.bat` 创建 `work\`、`Output_exe`。

### 第 1 段：提取英文并校正地址

1. 把原版程序放到 `input_exe\sai2.exe`。
2. 在仓库根目录双击 `1_extract.bat`（也可在命令行执行）。脚本会自动切到 `tools\`，先确保三个工作目录存在、检查输入程序是否就位，再依次执行：

   - `01.extract_en_from.py`：全文件扫描英文串 → `work\full_all.txt`
   - `07.extract_keys_and_text.py --cols56`：导出“文本偏移 + 英文” → `work\keys_and_texts_map-cols56.txt`
   - 合并两份锚点 → `work\full_en.txt`（若 `full_all.txt` 缺失，则只用 cols56 那份）
   - `04.地址矫正.py`：用英文原文反查并改写地址 → `work\en_cn_corrected.txt`

   用哪份词库：默认**自动取 `mappings\` 内日期最新的一份**，运行时打印 `Using map: ...` 供核对。
3. 运行结束后，`work\en_cn_corrected.txt` 即**待人工定稿的新翻译文件**。

想临时指定某个词库（而不是自动取最新），把文件名作为第一个参数传入即可：

```
1_extract.bat en_cn_map_fixed_20261206.txt
```

### 中间：人工定稿

- 直接编辑 `work\en_cn_corrected.txt`：按运行时列出的未匹配项补地址、修译法。
- **英文列必须逐字保留**，后续步骤依赖它做精确匹配。
- 定稿后无需改名，第 2 段会直接读取它。

### 第 2 段：打包并注入图标

在仓库根目录双击 `2_build.bat`。脚本会自动切到 `scripts\`，先确定用哪份词库，再执行：

- **确定词库（优先级）**：先看 `work\en_cn_corrected.txt`——存在就用它；不存在则自动回退到 `mappings\` 内日期最新的词库。无论走哪条，都会打印 `Using map: ...`。
- `01.apply_cn.py --map <上面确定的词库>`：读取 `input_exe\sai2.exe` 与词库，生成补丁后的 `Temp.exe`；
- 随即自动调用 `02.inject_rc图标_ctypes.py`，注入 **MAINICON / SAI / SAI2-FILE** 三组图标（取自 `scripts\图标\`），生成 `sai2.exe` 并删除 `Temp.exe`；
- 最后把 `sai2.exe` 搬入 `Output_exe\`。

完成后成品在 **`Output_exe\sai2.exe`**，运行日志在 `work\apply_log.txt`。

> 第 2 段同样需要 `input_exe\sai2.exe` 作为被替换的原版程序；若缺少，补上后重跑即可。

### 只想快速出成品（跳过人工定稿）

如果手头已有现成词库、不想跑第一段地址矫正，可直接双击 `2_build.bat`：它发现 `work\en_cn_corrected.txt` 不存在，会自动改用 `mappings\` 里最新的词库打包。流程更短，但译文未经本机地址矫正，界面可能残留个别未替换的词条。

---

## 🗂 目录结构

```
sai2-translation/
├─ 1_extract.bat        # 第 1 段：提取 + 地址校正（自动创建 input_exe\、work\、Output_exe\）
├─ 2_build.bat          # 第 2 段：选词库 + 打包 + 图标注入（自动创建 work\、Output_exe\）
├─ input_exe\           # 输入（只读）
│   └─ sai2.exe
├─ work\                # 中间产物与日志
├─ mappings\            # 翻译词库
├─ tools\               # 提取 / 校正脚本
├─ scripts\             # 替换 / 图标脚本 + 图标\
└─ Output_exe\          # 最终成品
```

---

## 🧰 开发者 / 分发者工具链

| 目录/文件 | 说明 |
|---|---|
| `tools/01.extract_en_from.py` | 全文件扫描英文串，产出候选锚点库 |
| `tools/07.extract_keys_and_text.py` | 按 PE 双指针结构导出“文本偏移 + 英文”，`--cols56` 输出可直接作 `04` 的输入 |
| `tools/04.地址矫正.py` | 用英文原文反查并改写映射表地址，产出新翻译文件 |
| `scripts/01.apply_cn.py` | 核心静态替换：读原版 exe 与词库，生成补丁后的 exe |
| `scripts/02.inject_rc图标_ctypes.py` | 写入三组图标资源 |
| `1_extract.bat` | 一键跑完第 1 段（01 → 07 → 合并锚点 → 04） |
| `2_build.bat` | 一键跑完第 2 段（选词库 → apply → 02 → 成品归位） |

> 旧版说明中提到的 `build.py` 一键脚本，已由 `1_extract.bat` + `2_build.bat` 两段式流程取代。不会 Python 的普通用户不用管这一段，直接提 Issue 即可。

---

## ❓ 常见问题

**运行时提示 `Put the original exe as input_exe\sai2.exe`**
把原版程序放进 `input_exe\` 并命名为 `sai2.exe` 后重跑。

**运行时提示 `Using map: ..\work\en_cn_corrected.txt`**
说明第 2 段用的是你第一段定稿的文件，这是期望行为。

**运行时提示 `Using map: ..\mappings\en_cn_map_fixed_...txt`**
说明 `work\en_cn_corrected.txt` 不存在，第 2 段已自动回退到 `mappings\` 内最新词库。若你已定稿却没被使用，检查该文件是否被误删或改名。

**界面仍有部分英文没汉化**
打开 `work\apply_log.txt`，查看开头的“跳过”清单。普通区只在中文 UTF-16 长度不超过英文时才原地替换；超长的行需改到 FORCE WRITE / 自动分配区（地址写 `0x????????`），这些界面才会汉化。

**官方更新后要怎么用新版本**
把新词库按 `en_cn_map_fixed_<8位日期>.txt` 命名放入 `mappings\`，第 1 段会自动选中日期最新的一份；要沿用旧版则用参数点名。

**只想重新打包、不想重新提取**
直接双击 `2_build.bat`：有定稿就用定稿，没有就用 `mappings\` 内最新词库。

**想只提取不打包**
只运行 `1_extract.bat`，改完词库再运行 `2_build.bat`。

---

## 📄 授权说明

- **代码**：GPL-3.0
- **词库**：CC BY-NC-SA 4.0

欢迎各位汉化作者自由提取词库用于非商业汉化项目（保留署名即可）。
严禁直接打包倒卖或用于商业收费。本仓库按“原样”提供，不承担因使用脚本导致的任何数据丢失风险。
