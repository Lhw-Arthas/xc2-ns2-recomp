# XC2 NS2 Recomp v0.3.1 — FSR 4.1.2 tuning-screen fix, half-res scaling fix, and a manifest-based upgrade path

> **Built out of love. Please support the official release and the future of the Xenoblade series.**

`v0.3.1` is a maintenance release for `v0.3.0`. Four player-visible bugs are fixed, the in-place upgrade path now verifies itself, and a moved install folder keeps working.

## Which file do I download?

| file | what it is | do I need it? |
|---|---|---|
| `XC2-package-dist-0.3.1.zip` | full player package: `0.3.1` launcher, updated `xc2_rt.dll`, `xc2_setup.py`, full toolchain | **yes** — new installs, manual upgrades, or `v0.2.2+` one-click **About → Updates** |
| `xc2-launcher-0.3.1-src.zip` | launcher source code | no |

*(Exact SHA-256 checksums are in `SHA256SUMS.txt` on the release page.)*

## What's new

### 1. FSR 4.1.2 no longer blacks out the Blade tuning screen ([#96](https://github.com/weile10000/xc2-ns2-recomp/issues/96))

FSR 4.1.2 writes `alpha = 0.0` into its `RGBA16F` output (TAAU writes `>= 1.0`). Blitted into the game's `RGBA8` target, the tuning screen's `SRC_ALPHA` composition turned the whole 3D scene transparent — only the UI stayed visible. The upscaler output now gets `alpha = 1.0` forced in place after the SDK pass, and the spatial branch writes `1.0` instead of `0.0`.

### 2. `native_res = 0` keeps its half-resolution effect targets ([#94](https://github.com/weile10000/xc2-ns2-recomp/issues/94))

Eight `640×360` targets silently fell back to `1x` at 4K because the `R32UI` light-mask fragment shader divides `gl_FragCoord.xy` by `render_scale` before its `OpImageTexelPointer` atomic. That coordinate is now rewritten back to the raw `gl_FragCoord`, so the whole chain keeps its `3x` scale. Verified on 4K: `earlyz_mask` rises to `1920×1080` and all eight fallbacks go to zero.

### 3. `native_res = 2` honours `render_quality`, and F1 stops overwriting it ([#94](https://github.com/weile10000/xc2-ns2-recomp/issues/94))

With `native_res = 2` and no explicit `native_w/h`, the target now follows `[upscale] render_quality`. Switching quality presets with **F1** keeps an explicit `native_res > 0`; only the `console` preset resets it to `0`.

### 4. Jitter is zeroed from the upscaler that is actually running ([#94](https://github.com/weile10000/xc2-ns2-recomp/issues/94), [#97](https://github.com/weile10000/xc2-ns2-recomp/issues/97))

The projection-jitter hook was only installed on one branch and read the ini string literally, so `spatial` and the default `native_res = 0` path kept their jitter. It is now installed unconditionally and reads the live upscaler from the runtime.

### 5. The device-lost dump now says how much VRAM was in use

A device loss at 4K looks identical whether the submission was bad or the heap was full. The dump (and the freeze report) now carries a `VRAM: used / total, pool copies, capture on/off, scene scale, output scale` line, so a report answers that question without a second round trip.

### 6. Upgrades verify themselves, and Play refuses a half-upgraded build ([#92](https://github.com/weile10000/xc2-ns2-recomp/issues/92), [#98](https://github.com/weile10000/xc2-ns2-recomp/pull/98), [#100](https://github.com/weile10000/xc2-ns2-recomp/pull/100))

Setup keeps a content-hashed `build/install-manifest.json` covering `lift`, `link`, `shaders` and `prefill`, so a routine runtime-only update no longer forces a relink or a shader prefill pass, and an existing install is seeded from what it already has instead of being rebuilt from scratch.

The launcher now acts on it. **About → Install update** syncs the new `runtime/*.dll` beside `xc2_boot.exe` while it installs (removing only DLLs a previous package shipped, never ones you added), and the **Play** button checks the manifest first: if an upgrade still needs a step, it turns into **Finish upgrade** and runs only the stale ones, so a half-upgraded install can no longer start a mixed build. A manifest that cannot be read is treated as "unknown, let them play" rather than a block, so a transient file lock never locks anyone out.

### 7. One font that covers every language

The HUD and the F1 overlay used to borrow whatever CJK font Windows happened to have. With a Korean game language that meant a row of `?` for every map, sub-area and landmark name the game supplies, and on a clean English Windows there was no Chinese font at all. This build ships **Source Han Sans SC** (SIL OFL-1.1, unmodified, 15.8 MB) as `fonts/SourceHanSansSC-Regular.otf` and uses it as the fallback: system fonts still win where they exist, so nothing changes on a machine that has them, and the bundled face is only read when the system chain cannot draw Hangul, kana or an ideograph.

### 8. Smaller things

- **The 3D navigation overlay speaks the game's language**: banner labels, the F3 toast and the key hint are localised for all eleven shipped languages (EN, JA, zh-Hans, zh-Hant, KO, FR, DE, IT, ES). The language now comes from the same resolution the game itself uses — `[system] language`, else your pick in the launcher, else Windows — instead of the voice-language key, which left an English banner over a Chinese UI.
- **Six missing Blade portraits**: KOS-MOS now reads `face.wilay`; five basic rare Blades that have no cell there and T-elos read the BC7 menu atlas `mnu_face.wilay`.
- **Voice line recovery**: events that store each take with a single-letter suffix (`…a` / `…b` / `…c`) were being skipped wholesale. The manifest grows from 15,246 to **16,236** lines; Hana-JS alone recovers ~269.
- **Setup writes relative paths** into `nxrt.ini` (`exefs`, `romfs`, `dlc`, `save_dir`), so a moved install folder still finds its own files and its saves.

## Installing / Upgrading to v0.3.1

- **From `v0.3.0` (recommended)**: **About → Check now → Install update**. This is the first release whose updater syncs the new `runtime/*.dll` beside `xc2_boot.exe` itself, and the first that gates **Play** on the result: if a step is still stale the button reads **Finish upgrade** and only that step runs. Extracting the new zip over the old folder does the same thing.
- **Clean install**: extract `XC2-package-dist-0.3.1.zip` into a new empty folder, launch `xc2-launcher.exe`, pick your own 3.0.1 dump, press **Set up**. On the very first launch the window may stay black for ~20–30 seconds while the driver compiles pipelines — wait, do not force-close.
- **From `v0.2.x`**: clean install is strongly recommended; use **Play → Import saves** to bring your progress over.

## Known issues

- **NVIDIA `VK_ERROR_DEVICE_LOST`** ([#81](https://github.com/weile10000/xc2-ns2-recomp/issues/81), [#89](https://github.com/weile10000/xc2-ns2-recomp/issues/89), [#97](https://github.com/weile10000/xc2-ns2-recomp/issues/97), [#101](https://github.com/weile10000/xc2-ns2-recomp/issues/101)): still open. This build adds the VRAM line to the dump precisely to pin it down — please attach a fresh report.
- **NVIDIA DLSS black lines** ([#74](https://github.com/weile10000/xc2-ns2-recomp/issues/74)): caused by the **NVIDIA app's DLSS model override**, not this build. Clear the override for this game.
- **Above-60 fps (90 / 120 fps) is experimental** ([#85](https://github.com/weile10000/xc2-ns2-recomp/issues/85)); 60 fps + Frame Generation is the recommended daily setting.
- **Supported platforms**: primary target is native **Windows 11 x64**; **Windows 10 x64** and **Linux / SteamOS (Proton / Wine)** are best-effort.

## Credits & Legal Notice

- **Community**: thanks to everyone who reported, sent logs and retested — several fixes here started as a report in this tracker.
- **Upstream & References**: **[nxrecomp](https://github.com/drakolordx7/nxrecomp)**, `Goldoire/fefw-recomp` *(upstream removed; vendored fork preserved in `third_party/fefw-recomp/`)*, **Ryujinx** (MIT), **[@capibawa](https://github.com/capibawa)** (`nxnative`), **[AksharDP/xc2-recomp](https://github.com/AksharDP/xc2-recomp)**, **[Lichii](https://github.com/zortos293/Lichii)**. Third-party libraries retain their own licences (see `licenses/` and `THIRD_PARTY_NOTICES.md`).
- **Licence**: **GPL-3.0-or-later**. No licence here grants any rights to Nintendo's copyrighted game code or assets.
- **Legal Notice**: independent, non-commercial fan project. Not affiliated with, sponsored by, or endorsed by Nintendo or MONOLITH SOFT. *Xenoblade Chronicles*, *Xenoblade Chronicles 2*, *Nintendo Switch*, and *Nintendo Switch 2* are trademarks of Nintendo.

---

# XC2 NS2 重编译 v0.3.1 —— 修复 FSR 4.1.2 调谐界面黑屏、半分辨率缩放，升级路径自带校验

> **始于热爱，请支持正版，为了《异度神剑》系列的未来。**

`v0.3.1` 是 `v0.3.0` 的维护版本：修掉四个玩家能看见的 bug，覆盖升级现在会自己校验，安装目录搬走之后也不会失联。

## 我该下哪个文件？

| 文件 | 是什么 | 需要吗 |
|---|---|---|
| `XC2-package-dist-0.3.1.zip` | 完整玩家包：`0.3.1` 启动器、新版 `xc2_rt.dll`、`xc2_setup.py` 与完整工具链 | **要** —— 全新安装、手动覆盖升级，或 `v0.2.2+` 启动器内一键更新 |
| `xc2-launcher-0.3.1-src.zip` | 启动器源码 | 不用 |

*（精确 SHA-256 校验值见发布页的 `SHA256SUMS.txt`。）*

## 本版变化

### 1. FSR 4.1.2 不再让异刃调谐界面黑屏（[#96](https://github.com/weile10000/xc2-ns2-recomp/issues/96)）

FSR 4.1.2 输出的 `RGBA16F` 里 `alpha` 恒为 `0.0`（TAAU 是 `>= 1.0`）。blit 进游戏的 `RGBA8` 目标后，调谐界面用 `SRC_ALPHA` 合成，整个 3D 画面直接变透明，只剩 UI。现在在 SDK 超分之后原地把 `alpha` 置回 `1.0`，spatial 分支也从写 `0.0` 改成写 `1.0`。

### 2. `native_res = 0` 下 640×360 的效果目标不再掉回 1x（[#94](https://github.com/weile10000/xc2-ns2-recomp/issues/94)）

4K 下有 8 个 `640×360` 目标悄悄退化成 `1x`，源头是 `R32UI` 光源掩码的片元着色器在 `OpImageTexelPointer` 之前把 `gl_FragCoord.xy` 除了 `render_scale`。现在这个坐标被改写回原始的 `gl_FragCoord`，整条链保住 `3x` 缩放。4K 实测 `earlyz_mask` 升到 `1920×1080`，8 个回落全部清零。

### 3. `native_res = 2` 开始尊重 `render_quality`，F1 不再覆盖它（[#94](https://github.com/weile10000/xc2-ns2-recomp/issues/94)）

`native_res = 2` 且没写 `native_w/h` 时，目标尺寸跟随 `[upscale] render_quality`。用 **F1** 切画质档位时，显式设置的 `native_res > 0` 会被保留，只有切到 `console` 才重置为 `0`。

### 4. 抖动零化改为按「运行时实际在跑的超分器」判断（[#94](https://github.com/weile10000/xc2-ns2-recomp/issues/94)、[#97](https://github.com/weile10000/xc2-ns2-recomp/issues/97)）

原来的 hook 只装在一个分支上，而且拿 ini 字符串做字面匹配，结果 `spatial` 和默认的 `native_res = 0` 路径一直带着抖动。现在无条件安装，并且直接读运行时真实的超分器状态。

### 5. 设备丢失日志现在会写明显存占用

4K 下丢设备，可能是提交非法，也可能是显存堆爆，光看日志分不出来。现在 dump 和冻结报告里多一行 `VRAM: 已用 / 总量、pool copies、capture 开关、场景缩放、输出缩放`，一份报告就能定性，不用再来回问一轮。

### 6. 升级路径自带校验，半升级的构建进不去游戏（[#92](https://github.com/weile10000/xc2-ns2-recomp/issues/92)、[#98](https://github.com/weile10000/xc2-ns2-recomp/pull/98)、[#100](https://github.com/weile10000/xc2-ns2-recomp/pull/100)）

构建目录里现在有一份内容哈希清单 `build/install-manifest.json`，覆盖 `lift` / `link` / `shaders` / `prefill` 四段。纯运行时的小版本更新不再强制重链、也不强制重跑着色器 prefill；老安装会按现有内容自动接管，不会让你白重编一遍。

启动器现在会真正用它：**关于 → 安装更新** 在安装过程中直接把新版 `runtime/*.dll` 同步到 `xc2_boot.exe` 旁边（只删上一版包内带过的 DLL，你自己放的绝不动），**「游玩」按钮**会先核清单——如果升级还差步骤，按钮变成「**完成升级**」，只跑缺的那几步，半升级的安装再也进不了混搭构建。清单读不出来时按「未知、放行」处理而不是拦人，一次瞬时文件占用不会把人锁在门外。

### 7. 一套字体覆盖所有语言

HUD 和 F1 浮层此前只能借 Windows 上碰巧有的中文字体。韩语界面下，游戏给出的地图名、子区域名、地标名会整排显示成 `?`；干净的英文版 Windows 上更是一个中文字体都没有。这一版内置 **思源黑体 SC**（SIL OFL-1.1，未修改，15.8 MB），放在 `fonts/SourceHanSansSC-Regular.otf` 作为兜底：有系统字体的机器仍用系统字体，观感完全不变；只有在系统字体画不出韩文、假名或汉字时才会读取它。

### 8. 其他

- **3D 导航浮层改用游戏本身的界面语言**：横幅标签、F3 提示和按键说明覆盖全部 11 种发售语言（英、日、简中、繁中、韩、法、德、意、西）。语言来源也改成和游戏一致——`[system] language` → 启动器里选的语言 → Windows，而不再读语音语言那个键（之前中文界面配英文语音就会出英文横幅）。
- **补齐六个头像**：KOS-MOS 走 `face.wilay`；五个基础稀有异刃与 T-elos 走 BC7 菜单图集 `mnu_face.wilay`。
- **语音找回**：把每个 take 存成单字母后缀（`…a` / `…b` / `…c`）的事件此前被整批跳过。清单从 15,246 条涨到 **16,236** 条，仅花JS 一个角色就找回约 269 条。
- **构建写相对路径**：`nxrt.ini` 里的 `exefs`、`romfs`、`dlc`、`save_dir` 都写成相对安装目录，整个文件夹搬走后游戏和存档都还能找到自己。

## 安装 / 升级到 v0.3.1

- **从 `v0.3.0` 升级（推荐）**：**关于 → 检查更新 → 安装更新**。这是第一个更新器会自己把新版 `runtime/*.dll` 同步到 `xc2_boot.exe` 旁边的版本，也是第一个会拿结果去卡「游玩」的版本：如果还有步骤没做完，按钮会显示「**完成升级**」，点了只跑缺的那步。手动「解压覆盖旧目录」效果相同。
- **全新安装**：把 `XC2-package-dist-0.3.1.zip` 解压到新的空文件夹，打开 `xc2-launcher.exe`，指定你自己的 3.0.1 Dump，点 **「开始构建」**。首次启动画面可能黑 20–30 秒（驱动在编译管线），等一下，别强杀。
- **从 `v0.2.x` 升级**：仍建议全新安装，用 **「游玩 → 导入存档」** 迁移进度。

## 已知问题

- **N 卡 `VK_ERROR_DEVICE_LOST`**（[#81](https://github.com/weile10000/xc2-ns2-recomp/issues/81)、[#89](https://github.com/weile10000/xc2-ns2-recomp/issues/89)、[#97](https://github.com/weile10000/xc2-ns2-recomp/issues/97)、[#101](https://github.com/weile10000/xc2-ns2-recomp/issues/101)）：仍未解决。这一版正是为此在日志里加了 VRAM 行，遇到请附一份新报告。
- **N 卡 DLSS 黑线**（[#74](https://github.com/weile10000/xc2-ns2-recomp/issues/74)）：来自 **NVIDIA app 的 DLSS 模型覆盖**，不是本版的问题，清掉该游戏的覆盖即可。
- **90 / 120 fps 属实验性**（[#85](https://github.com/weile10000/xc2-ns2-recomp/issues/85)）；日常推荐 60 fps + 帧生成。
- **支持平台**：主要目标为原生 **Windows 11 x64**；**Windows 10 x64** 与 **Linux / SteamOS（Proton / Wine）** 为尽力适配。

## 致谢与法律声明

- **社区**：感谢每一位提交报告、日志并参与复测的玩家——这一版里有好几个修复，起点就是 issue 里的一份日志。
- **上游与参考**：**[nxrecomp](https://github.com/drakolordx7/nxrecomp)**、`Goldoire/fefw-recomp` *（上游已删除，fork 保留在 `third_party/fefw-recomp/`）*、**Ryujinx**（MIT）、**[@capibawa](https://github.com/capibawa)**（`nxnative`）、**[AksharDP/xc2-recomp](https://github.com/AksharDP/xc2-recomp)**、**[Lichii](https://github.com/zortos293/Lichii)**。第三方库保留各自许可证（见 `licenses/` 与 `THIRD_PARTY_NOTICES.md`）。
- **许可证**：**GPL-3.0-or-later**。本项目不授予任何任天堂游戏代码或素材的权利。
- **法律声明**：独立、非商业的爱好者项目，与任天堂、MONOLITH SOFT 无隶属或背书关系。*异度神剑*、*异度之刃 2*、*Nintendo Switch*、*Nintendo Switch 2* 为任天堂商标。
