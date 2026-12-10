<div align="center">

<img src="docs/images/logo-badge.svg" height="140" alt="nx2Arm">

<h1>nx2Arm</h1>

**你的 Switch 游戏，原生跑在安卓与 ARM Linux 上。**

不是模拟器。移植、构建、运行都在设备上完成，不需要电脑。

[![Stars](https://img.shields.io/github/stars/zFitness/nx2Arm?style=social)](https://github.com/zFitness/nx2Arm/stargazers)
[![Forks](https://img.shields.io/github/forks/zFitness/nx2Arm?style=social)](https://github.com/zFitness/nx2Arm/network/members)
[![Issues](https://img.shields.io/github/issues/zFitness/nx2Arm?style=flat)](https://github.com/zFitness/nx2Arm/issues)
[![License](https://img.shields.io/github/license/zFitness/nx2Arm?style=flat&label=license)](LICENSE)

[![中文](https://img.shields.io/badge/🇨🇳_中文-current-green)](README.zh.md)
[![English](https://img.shields.io/badge/🇺🇸_English-available-blue)](README.md)

| 🎮 **游戏数量** | 📱 **安卓 + ARM Linux** | 🤖 **内置 Agent** | 📚 **移植案例与文档** |
|:---:|:---:|:---:|:---:|
| **[<!-- count:ported -->118 / 219<!-- /count --> 个档案](docs/PORT_CHECKLIST.md)**<br>所有游戏都可以尝试移植 | 手机 APK 与 ARM64 Linux 启动器（AppImage）<br>同一套移植流水线，设备自己构建 | 跑在设备自己的 Linux 环境里<br>离线案例知识库，自己读日志排错 | [移植指南](docs/PORTING_GUIDE.md) · [完整清单](docs/PORT_CHECKLIST.md)<br>[快速开始](docs/GETTING_STARTED.md) |

</div>

## 四块屏幕上跑同一份游戏

### 安卓手机

| 游戏库 | 构建页面 |
|:---:|:---:|
| <img src="docs/images/android-4.jpg" width="100%" alt="游戏库"> | <img src="docs/images/android-3.jpg" width="100%" alt="构建页面"> |
| 内置Agent | 游戏页面 |
| <img src="docs/images/android-2.jpg" width="100%" alt="内置Agent"> | <img src="docs/images/android-1.jpg" width="100%" alt="游戏页面"> |

### DroidDeck（ARM64 平板）

| 添加应用 | 桌面构建游戏 |
|:---:|:---:|
| <img src="docs/images/droiddeck-1.jpg" width="100%" alt="添加应用"> | <img src="docs/images/droiddeck-2.jpg" width="100%" alt="桌面构建游戏"> |
| 添加到Steam库 | 运行游戏 |
| <img src="docs/images/droiddeck-4.jpg" width="100%" alt="添加到Steam库"> | <img src="docs/images/droiddeck-3.jpg" width="100%" alt="运行游戏"> |

*DroidDeck 真机截图。*

### Droidspaces（Ubuntu 26.04 容器）

| 桌面启动器构建游戏 | 运行游戏（L3+R2换出菜单） |
|:---:|:---:|
| <img src="docs/images/droidspaces-1.png" width="100%" alt="桌面启动器构建游戏"> | <img src="docs/images/droidspaces-2.png" width="100%" alt="运行游戏（L3+R2换出菜单）"> |

*Droidspaces 容器真机截图。*

### Armada OS（SteamOS 风格的 ARM64 掌机系统）

<img src="docs/images/platforms/armadaos.svg" width="100%" alt="Armada OS 占位示意图：左为启动器库页，右为 Steam 游戏库">

*左：启动器库页；右：Steam 库。示意图为占位图，待替换成真机截图。*

---

#### 🆕 最新亮点

- **改名 nx2Arm**：项目的新名字，定位是「安卓 + ARM Linux，设备端原生移植与运行」。
- **设备端自移植**：选一个游戏文件，点开始移植，后台跑完进库即玩；glibc rootfs 让工具在设备上原生执行，不用 proot，不需要 root。
- **游戏内菜单**：☰ 或返回键打开宿主绘制的菜单，虚拟手柄、画面选项、状态计数与样式，四个页签。「游戏 → 帧生成」可以选择关闭或 LSFG 2×。集成 Vela 的主 App 在骁龙 8 至尊版第五代（SM8850）上还可选 RIFE Ultra Fast（224×128）和 RIFE Quality（288×160）。两个尺寸是模型输入分辨率。[构建说明](docs/DEVELOPMENT_GUIDE.md#vela-rife-on-android)
- **导出游戏为 APK**：数据包连同宿主打包成可独立安装的游戏，装完不再需要本 App。
- **ARM Linux 线**：同一个宿主构建成 Linux ELF，启动器（AppImage）一键运行数据包；已在 Droidspaces 容器真机跑通两款游戏。

---

## nx2Arm 是什么

nx2Arm 把你自己的 Switch 游戏搬到 ARM 设备上运行：游戏自己的 arm64 代码在设备上原生执行，Switch 的系统服务由宿主程序顶替，NVN 图形调用重放到 Vulkan 上。**它不是模拟器**——你提供游戏文件和密钥，设备在几分钟到几十分钟内把它构建成能直接运行的数据包。

两个门面跑同一套移植流水线：

- **安卓手机上的 App**（APK）：移植、游戏库、运行、助手都在手机里完成，全程没有电脑。
- **ARM64 Linux 上的启动器**（一个 AppImage）：库页运行数据包，构建页在设备上跑同一条流水线，还能加桌面条目与 Steam 条目。

项目的根基是上游的 [nx2android](https://github.com/shirai91/nx2android)（在电脑上移植打包的工具）与 [seedds/nxnative](https://github.com/seedds/nxnative)（宿主、NVN→Vulkan 回放与着色器翻译的引擎）。**自带游戏文件和密钥；本仓库不含任何游戏内容与密钥。**

## 运行要求

### 安卓

- **安卓 8.0（API 26）以上**。
- **空闲空间 1.5 GB 起**：APK 约 272 MB，首次启动的环境约 700 MB，再加上你自己的游戏文件和数据包。
- **GPU 要能读 BC 压缩纹理**：App 只在**高通 Adreno**（骁龙）上开发和测试 —— 实测设备是联想拯救者 Y700（骁龙 8 Elite，Adreno 830）。Xclipse（Exynos 2200 及以后）按理也能读 BC 纹理，但没有实测。
- **其它 GPU（天玑 Mali/Immortalis、PowerVR）**：没有实测。它们读不了 BC 纹理，运行时改用 CPU 解码 —— 更慢，也更占内存。跑通了告诉我们是什么设备。

### ARM Linux

**ubuntu/debian:** 首先执行下面的命令：

```sh
sudo apt-get install -y -qq \
  libsdl3-dev libavcodec-dev libswscale-dev libavutil-dev pkg-config
```

**arch:** 首先执行下面的命令：

```sh
sudo pacman -S --needed --noconfirm \
  sdl3 ffmpeg pkgconf
```

- **一台完整的 ARM64 Linux 机器**（例如 DroidDeck 平板上的 Droidspaces 容器），不是 APK 里那套 rootfs。
- 系统要有 **glibc、python3、桌面会话（X11/Wayland）** 和 **Vulkan 驱动**（游戏要，启动器不要）。界面依赖以 [launcher/README.md](launcher/README.md)、[packaging/arm-linux/README.md](packaging/arm-linux/README.md) 为准：薄包只带代码，厚包（`--with-toolchain`）带 Qt 轮子、clang 工具链与 .NET runtime。
- 没有 FUSE 的机器用 `APPIMAGE_EXTRACT_AND_RUN=1 ./nx2Arm-arm64.AppImage` 解包运行。
- 玩家流程不依赖 ADB 或 root；ADB 只是开发/测试通道。档案走 release 的档案包导入，或直接用带档案的厚包。

### 共同的

- **自己的游戏文件和 `prod.keys`**，都从你自己的 Switch 导出。工具不会替你下载，本项目也不提供获取密钥的方法或链接。

## 安装

### 安卓

1. **下载 App**：从 [Releases](https://github.com/zFitness/nx2Arm/releases/latest) 下载 APK，用系统自带的安装器安装（首次安装要允许未知来源）。
2. **走一遍引导**：存储访问 → 环境 → 密钥 → 完成。环境（rootfs、编译工具和 .NET runtime，约 700 MB）只解压一次，之后更新 App 只带新的小工具。
3. **开始用**：构建页发起移植，游戏库页运行游戏。跳过的步骤随时能在设置里补，库里的入口会提醒缺什么。

### ARM Linux

1. **下载启动器**：从 [Releases](https://github.com/zFitness/nx2Arm/releases/latest) 拿 ARM64 的 AppImage，加上执行权限直接启动；`./nx2Arm-arm64.AppImage --check` 可以在不开窗口的情况下检查这台机器。
2. **导入档案包**：设置页导入 release 的 `nx2arm-profiles-r<版本>-<commit>.zip`，和手机 App 的导入方式一样。
3. **构建与运行**：Build 页选游戏文件开始构建，Library 页点 **Run** 运行数据包。包自带宿主二进制、模块与 `env.txt`，运行不需要 AppImage 本身。

这条线目前是手工分发的测试交付，**不走发布 tag**；APK 仍是本 fork 唯一的发布物。

## 移植游戏

### 在设备上移植（推荐）

- **安卓**：构建页点 **选择游戏文件**，选本体（旁边的更新和 DLC 会一起带上），再点 **开始移植**。移植在后台跑，通知栏里能看到进度；跑完数据包直接出现在游戏库里。
- **ARM Linux**：Build 页选游戏文件，卡片会读出它装了什么、能不能移植；阶段和耗时逐条出现，日志在下面，失败或取消都不留残留。

移植选项：**Touch game**（屏幕手柄一开始隐藏）、**60 fps**、**Experimental port**（还没适配的游戏）。

### 在 ARM64 Linux 机器上移植（AppImage）

本仓库自己的桌面包，面向 DroidDeck 平板线和其它 ARM64 Linux 机器：从 [Releases](https://github.com/zFitness/nx2androidX/releases/latest) 下载 `nx2arm-<version>-linux-arm64-with-profiles.AppImage`，加可执行权限后运行——**Build** 页在机器上直接移植游戏，**Library** 运行。机器需提供 SDL3、Vulkan 和（可选的）FFmpeg；Build 页的第一张卡片会列出缺什么、并给出安装命令（详见 [packaging/arm-linux/README.md](packaging/arm-linux/README.md)）。

### 在 PC 或 Mac 上移植

PC 端工具由上游 nx2android 发布；本仓库的发布页放 APK、档案包和 ARM64 AppImage。

1. 从上游 [nx2android Releases](https://github.com/shirai91/nx2android/releases/latest) 下载对应平台的压缩包（Windows / macOS ARM / Linux x64 / Linux ARM64），解压后启动 **nx2android**。
2. **Setup** 页：点 **Download missing tools**（Android NDK、.NET SDK 和 platform-tools，约 1 GB），设置你的 **prod.keys**，每一行都会变绿。
3. **Port** 页：选择放着 NSP、XCI、NSZ 或 XCZ 文件的文件夹（本体、更新、DLC），点 **Port**。
4. 数据包留在游戏文件夹里；手机 App 读的是自己私有目录里的那份，想在手机上玩就在手机上移植。其实完全不需要电脑。

### 常见开关

- **触屏玩的游戏**：勾 **Touch game**（电脑端 `--touch`）。屏幕手柄一开始隐藏，除了菜单按钮以外的触摸都交给游戏；暂停菜单里可以再把手柄叫出来。
- **热闹场景里被绘制调用拖慢的游戏**：电脑端勾 **Multithread replay**（`--mt-replay`），游戏的 Vulkan 命令改到单独的线程上记录，下次不带这个选项重新移植之前一直生效。
- **想摆弄屏幕按键**：暂停菜单的 **Gamepad** 页签 → **Edit layout**，拖动移动、双指或 **− / +** 缩放；**Save** 保留，**Cancel** 丢弃，**Snap to grid** 默认关且会记住。
- **日志里出现 "AllocateAddressRegion … refused (0x1803)"**：把 **Extra address space**（`--alias-headroom`）调到 16 GB，再不行 24 GB；[packaging/INSTALL.md](packaging/INSTALL.md#when-something-goes-wrong) 说得更细。
- **着色器在 Oodle 压缩包里**（《阿尔宙斯》《Z-A》）：设备上移植时本机就解了；桌面工具移植时这一步在连着的设备上跑，请备好 platform-tools（adb）并打开 USB 调试。
- **中文或韩文显示成 `???`**（电脑端）：把含这些字符的 TrueType 字体设为 **System font**（`--shared-font`，单个 `.ttf`，不是 `.ttc`）；`devtools/make_shared_font.py` 可以把你手上的字体合成一个。
- **游戏要读主机系统数据**：电脑端把系统文件（`.nca`）拷到文件夹，用 `--firmware <文件夹>` 指定；不给的话宿主用空的替身（安卓自带字体、生成的图标）。

## 游戏

移植器自带 **<!-- count:ported -->118 / 219<!-- /count -->** 个档案，所有游戏都可以尝试移植。这里不逐款罗列：每款游戏的状态、版本、实测设备与署名都在 [docs/PORT_CHECKLIST.md](docs/PORT_CHECKLIST.md)。

## 限制

- **只跑有档案的游戏**：列表之外的游戏需要先做 bring-up；起点是上游的 [调查手册](nxnative/docs/agents/README.md)（提取、测绘、攻关、图形、调试）。
- **安卓的 GPU 兼容面**：开发和测试都在高通 Adreno 上；其它 GPU 只能走 CPU 解码 BC 纹理，更慢也更占内存。
- **ARM Linux 还年轻**：宿主已在 Droidspaces 容器真机跑通 Mario vs. Donkey Kong 和 13 Sentinels: Aegis Rim（均 60 fps），**不能推及全游戏兼容**；其它游戏、手柄虚拟按键与 ImGui 菜单收尾都未验证。AppImage 自 v0.4.1-alpha03 起随发布 tag 一同发布，仍是早期构建。
- **自带文件**：仓库、App 和任何发布包里都没有游戏数据、固件或密钥，也不替你下载或查找。

## 为开发者

从零开始看：[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md) —— 要装哪些工具、两个开发循环（桌面工具和手机 App）、测试怎么跑、发布怎么走。从仓库跑起来、命令行、仓库结构、打包、测试和提交信息规范：[docs/DEVELOPMENT_GUIDE.md](docs/DEVELOPMENT_GUIDE.md)；它是怎么搭起来的：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。ARM Linux 线的入口是 [launcher/README.md](launcher/README.md)、[launcher/SPEC.md](launcher/SPEC.md) 与 [packaging/arm-linux/README.md](packaging/arm-linux/README.md)。

APK 的构建是 `bash packaging/android-apk/build_apk.sh`（加 `release` 出发布包），ARM Linux 的 AppImage 用 `packaging/arm-linux/build_appimage.py`。提交信息走 Conventional Commits，由 `.githooks/commit-msg` 校验。

## 参与贡献

欢迎贡献，第一个贡献不必是代码。

- **某个游戏在你设备上能跑了？** 提一个 **Game report** issue：游戏、设备、版本和帧率；它会把游戏写进清单，并署上你的名字。
- **某个游戏还跑不起来？** 提一个 **Port request** issue；有些游戏根本没法移植，issue 会写明是哪些，下一个人不用再白忙一晚。
- **想移植一个游戏？** [docs/PORTING_GUIDE.md](docs/PORTING_GUIDE.md) —— 完整流程，在设备上或电脑上都能做，而且全程其实用不上电脑。
- **想改代码、文档或做翻译？** [CONTRIBUTING.md](CONTRIBUTING.md) —— 规则、仓库结构、测试和提交信息规范。

还没做完的代办，欢迎社区贡献：

- [ ] **Linux 硬件解码**
- [ ] **金手指和模组**
- [ ] **更多游戏支持**
- [ ] **构建成功率**

没有合适模板的问题也欢迎：开一个 issue，打上 `question` 标签即可。

## 致谢

这条分支站在别人的地基上：

- **[nx2android](https://github.com/shirai91/nx2android)** —— 本仓库基于的项目：PC 端把游戏移植打包成 APK；它的维护者与贡献者是助手知识库的来源，几百个 PR 蒸馏成随 App 一起发的诊断。
- **[seedds/nxnative](https://github.com/seedds/nxnative)** —— 底下的引擎：顶替主机系统服务的宿主、NVN→Vulkan 回放、着色器翻译器，以及众多移植参照的档案。上游 MIT；本 fork（`nxnative/`）与本仓库其余部分一样 GPL-3.0-or-later。
- **nxnative 的各位贡献者** —— 引擎、工具链和档案都是他们写的。
- **两个上游的维护者们** —— 审陌生人递来的 PR，也给像这条分支一样的来路留一扇门。
- **[NX2Apple](https://github.com/LNPANDY/NX2Apple)** —— 同一条引擎的苹果路线：macOS 构建器和 iPhone/iPad 共享的游戏库；README 风格也参考了它。
- **[BananaNative](https://github.com/Raphix91/BananaNative)** —— 把引擎带到安卓、让几款 Switch 2 游戏在手机上原生跑起来的分支。
- **[Mesa](https://www.mesa3d.org/)** —— Turnip，可下载的 Adreno Vulkan 驱动。
- **[Armada](https://armadaos.dev/)** —— SteamOS 风格的 ARM 掌机系统，让同一套数据包活在游戏模式与 Steam 库里。
- **所有提 issue、投补丁、写档案、翻译文档的人** —— 这条分支也站在他们的工作上。

## 法律

### 密钥与游戏文件

移植需要你自己的 `prod.keys` —— 你的主机自己用的密钥。本仓库及其发布包里没有密钥、游戏文件、固件或任何从游戏里提取出来的东西，工具也从不下载这些，本项目不提供获取密钥的方法或链接。两者都从你自己的 Switch 导出，不要把它们或做出来的数据包分享出去。

本工具用于运行你自己拥有之游戏的个人备份。你如何获取游戏文件与密钥、在你所在的地方这样做是否合法，由你自行判断并承担。

### 商标

Switch、NVN 以及这份 README 里出现的游戏名称，是任天堂和各自发行商与开发者的商标；这里只用它们来标明本工具兼容哪些游戏，以及解释技术细节。本项目与它们没有任何关联，也未得到它们的认可或赞助。

### 免责

软件按 [LICENSE](LICENSE) 中的许可「按原样」提供，不作任何明示或暗示的担保；使用风险由你承担。

## 贡献者

这个仓库历史里的每一个人，以及以后带着 PR 来的人：移植一个游戏、修一个设备上的 bug、改一处文档，都算。一份"某个游戏在我这儿能跑"的报告也算。

<!-- ALL-CONTRIBUTORS-LIST:START - Do not remove or modify this section -->
<!-- prettier-ignore-start -->
<!-- markdownlint-disable -->
<table>
  <tbody>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/shirai91"><img src="https://avatars.githubusercontent.com/u/8848513?v=4&size=100" width="100px" height="100px" alt="Tung Pham"/><br /><sub><b>Tung Pham</b></sub></a><br /><a href="https://github.com/zFitness/nx2androidX/commits?author=shirai91" title="Code">💻</a> <a href="https://github.com/zFitness/nx2androidX/commits?author=shirai91" title="Documentation">📖</a> <a href="https://github.com/zFitness/nx2androidX/commits?author=shirai91" title="Tests">⚠️</a> <a href="https://github.com/zFitness/nx2androidX/pulls?q=is%3Apr+reviewed-by%3Ashirai91" title="Reviewed Pull Requests">👀</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/zFitness"><img src="https://avatars.githubusercontent.com/u/41500499?v=4&size=100" width="100px" height="100px" alt="zfitness"/><br /><sub><b>zfitness</b></sub></a><br /><a href="https://github.com/zFitness/nx2androidX/commits?author=zFitness" title="Code">💻</a> <a href="https://github.com/zFitness/nx2androidX/commits?author=zFitness" title="Documentation">📖</a> <a href="https://github.com/zFitness/nx2androidX/commits?author=zFitness" title="Tests">⚠️</a> <a href="https://github.com/zFitness/nx2androidX/pulls?q=is%3Apr+reviewed-by%3AzFitness" title="Reviewed Pull Requests">👀</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/15622162922"><img src="https://avatars.githubusercontent.com/u/49612681?v=4&size=100" width="100px" height="100px" alt="15622162922"/><br /><sub><b>15622162922</b></sub></a><br /><a href="https://github.com/zFitness/nx2androidX/commits?author=15622162922" title="Code">💻</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/mijuu"><img src="https://avatars.githubusercontent.com/u/3092175?v=4&size=100" width="100px" height="100px" alt="Raymond"/><br /><sub><b>Raymond</b></sub></a><br /><a href="https://github.com/zFitness/nx2androidX/commits?author=mijuu" title="Code">💻</a> <a href="https://github.com/zFitness/nx2androidX/commits?author=mijuu" title="Tests">⚠️</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/MWadstein"><img src="https://avatars.githubusercontent.com/u/5479920?v=4&size=100" width="100px" height="100px" alt="Mathew Wadstein"/><br /><sub><b>Mathew Wadstein</b></sub></a><br /><a href="https://github.com/zFitness/nx2androidX/commits?author=MWadstein" title="Code">💻</a></td>
    </tr>
  </tbody>
</table>

<!-- markdownlint-restore -->
<!-- prettier-ignore-end -->

<!-- ALL-CONTRIBUTORS-LIST:END -->

## 许可

本仓库自己拥有并维护的代码 —— 移植器、桌面工具、手机 App、打包、文档，以及本 fork 维护的 nxnative 引擎树 —— 是 GPL-3.0-or-later：[LICENSE](LICENSE)。[NOTICE.md](NOTICE.md) 说明这些条款覆盖什么、各项的版权归谁、以及本仓库延续了哪些上游代码。树里的第三方代码保留各自的许可，每个组件都列在 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

手机 App 使用的第三方组件见[第三方声明](THIRD_PARTY_NOTICES.md)和 [Android 组件说明](android/NOTICE.md)。
