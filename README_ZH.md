# imedoc

[![PyPI](https://img.shields.io/pypi/v/imedoc.svg)](https://pypi.org/project/imedoc/)
[![CI](https://github.com/haonan-ai/imedoc/actions/workflows/ci.yml/badge.svg)](https://github.com/haonan-ai/imedoc/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/haonan-ai/imedoc)](https://github.com/haonan-ai/imedoc/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab.svg)](pyproject.toml)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

**零依赖的 Linux（原生支持 Ubuntu/Debian `apt`、CachyOS/Arch `pacman`、Fedora/RPM `dnf` 与 openSUSE `zypper` 四大阵营）中文与 CJK 输入法体检诊断、智能一键配置、桌面应用兼容修复与无损回滚工具。**

[English Documentation (README.md)](README.md) · [下载 .deb / .pyz](https://github.com/haonan-ai/imedoc/releases) · [社区讨论区](https://github.com/haonan-ai/imedoc/discussions) · [姊妹工具：`crispdesk`（高分屏缩放 & 中文字体医生）](https://github.com/haonan-ai/crispdesk)

![imedoc 本地可视化工作台（开箱体检与一键入口）](assets/ui-workbench.png)

![imedoc Fcitx5 极简皮肤实时预览与搜狗 .scel 词库无损迁移](assets/ui-themes.png)

---

## 为什么需要 `imedoc`？

如今 Linux 上的开源中文输入法引擎和词库（`Fcitx5`、`Rime`、雾凇拼音 `rime-ice`、万象拼音 `rime-wanxiang` 等）其实已经非常成熟，但普通用户在 **Ubuntu 22.04 / 24.04 / 26.04** 上依然频频踩坑：

- Ubuntu 默认自带的 `ibus-libpinyin` 词库陈旧、容错与整句体验较差；
- 搜狗 / 百度 / 讯飞 Linux 版长期停更或与 Wayland 冲突，微信输入法无官方 Linux 客户端；
- **Ubuntu 默认桌面 GNOME（Mutter）至今原生不支持 Wayland 的 `zwp_input_method_v2` 协议**。照搬网上的零散教程极易导致 IBus / Fcitx5 / 残留 Fcitx4 互相打架、环境变量误写为 `fcitx5`（Qt5/WPS/微信只认 `fcitx`）、漏装 `librime-plugin-lua`，以及 **VS Code、Cursor、Chrome、Obsidian、微信 Linux 版、WPS Office** 打不出中文或候选框不跟随光标。

`imedoc` 用一个**纯 Python 3 标准库、零第三方依赖的命令行工具**，打通“选型 → 装机 → 体检 → 修复 → 无损回滚”的最后一公里。

---

## 快速开始（≤ 3 步）

> 仅需 **Python 3.10+**（Ubuntu 22.04 / 24.04 / 26.04、Debian 12+、CachyOS / Arch Linux、Fedora Workstation 均已预装，彻底规避 PEP 668 `pip` 报错）。

### 1. 安装（自带系统应用菜单图标，不懂终端也能点开用）
```bash
# 方式 A（Ubuntu / Debian 新手最推荐）：安装 Release 的 .deb 包，装完直接在开始菜单点开「imedoc 输入法医生」！
sudo apt install ./imedoc_<version>_all.deb

# 方式 B（Arch / CachyOS / Manjaro 原生打包安装）：下载 Release 的 PKGBUILD 一键构建安装（含菜单图标）
curl -fsSLO https://github.com/haonan-ai/imedoc/releases/latest/download/PKGBUILD && makepkg -si

# 方式 C（NixOS / Nix Flakes 用户）：
nix run github:haonan-ai/imedoc -- ui

# 方式 D（一行命令免 pip 用户态安装：自动探活国内镜像容错 + 自动添加应用菜单图标）：
curl -fsSL https://raw.githubusercontent.com/haonan-ai/imedoc/main/install.sh | bash

# 方式 E（开发者 / uvx 免安装体验）：
uvx imedoc ui                  # 直接打开纯本地可视化工作台（含实时打字验真沙盒）
uvx imedoc doctor
pipx install imedoc            # 或：uv tool install imedoc
```
也可以源码免安装直接运行（`PYTHONPATH=src python3 -m imedoc doctor`），或随时运行 `imedoc desktop-entry` 安装/移除桌面菜单图标。

### 2. 一键体检（纯只读，不改动任何文件）
```bash
imedoc doctor
```

### 3. 一键开箱即用安装（自动配好输入法档案、预编译词库并修复应用兼容）
```bash
# 一条命令搞定装包、词库拉取与预编译、输入法档案/GNOME 输入源同步、以及应用兼容修复
# 国内网络建议加 `--mirror auto` 自动测速直连/镜像，避免 git clone 卡死
imedoc setup --mirror auto

# 自由组合：框架 (fcitx5/ibus) + 引擎 (rime/pinyin) + 词库 (rime-ice 雾凇 / wanxiang 万象 / rime-frost 白霜) + 全拼/双拼
imedoc setup --framework fcitx5 --engine rime --dict rime-frost --schema flypy
# 也可使用交互式终端向导或纯本地可视化 Web UI（仅监听 127.0.0.1，零外网请求）：
imedoc setup -i
imedoc ui

# 可选：小鹤/微软/自然码双拼 + 万象开源长句语法模型（CC-BY-4.0）
imedoc setup --schema flypy --with-grammar

# 可选：调优 HiDPI 字体、横/竖排、模糊音、左 Shift、内嵌预编辑防闪烁、数字/英文后自动半角标点、云拼音后端及防 IDE 冲突快捷键
imedoc tune --layout horizontal --hidpi --font "Noto Sans CJK SC 13" --page-size 7 --hotkey super+space --fuzzy south --shift-behavior commit_code --preedit-mode none --smart-punctuation --cloud-pinyin baidu

# 一键换上 6 款内置极简高颜值 Fcitx5 皮肤（wechat-light/dark、macos-light、nord-dark、catppuccin-mocha、solarized-light）
imedoc theme wechat-light --layout horizontal

# 一键无损迁移并导出搜狗 .scel / 百度 .bdict / QQ .qpyd 二进制细胞词库或文本词库（同时支持 Rime 与 Fcitx5 内置拼音！）
imedoc import-dict ./sogou_terms.scel                       # -> Rime（不破坏上游 Git 更新）
imedoc import-dict ./baidu_terms.bdict --mode fcitx5-pinyin # -> Fcitx5 内置拼音二进制 .dict
imedoc export-dict my-words.txt                             # -> 导出便携 UTF-8 词库
imedoc dict list

# 配置高频快捷短语、查看实时状态看板，或对正在运行的桌面应用与 D-Bus 门户做实时取证
imedoc phrase add yx me@example.com
imedoc status
imedoc live

# 换电脑/重装系统一键打包与恢复个人输入法配置、词库、皮肤与应用修复（含 SHA-256 校验与回滚）
imedoc bundle export my-ime-backup.tar.gz
imedoc bundle import my-ime-backup.tar.gz

# 日后随时一键更新上游词库（自动保护自定义词库与配置）
imedoc update

# 随时一键字节级无损回滚
imedoc restore latest
```

---

## 真实体检输出示例（Ubuntu 24.04.5 LTS 实机）

```text
====================================================================
  imedoc — Linux 输入法健康体检报告
====================================================================

[系统环境概览]
  OS         : Ubuntu 24.04.5 LTS (x86_64)
  Desktop    : gnome (raw: n/a)
  Session    : x11
  Framework  : ibus (im-config: ibus)
  Daemons    : ibus
  Apps found : 8 tracked CJK-sensitive desktop entries
  针对当前环境的推荐方案：fcitx5-rime

[诊断结果]
  [WARN ] IME001 检测到旧版 Fcitx 4 残留配置包（fcitx-bin）
          -> 建议: 清理残留配置：`sudo apt purge fcitx-bin`
  [WARN ] IME003 当前仅安装了 Ubuntu 默认自带的 `ibus-libpinyin`（智能拼音）
          -> 建议: 运行 `imedoc setup --preset fcitx5-rime` 一键升级到现代开源词库方案。
  [WARN ] IME013 检测到 6 个已安装应用缺少输入法兼容配置 (auto-fixable)
          受影响应用：WeChat Linux (wechat.desktop), WPS Office (wps-office-*.desktop)...
          -> 建议: 运行 `imedoc fix --dry-run` 预览 `~/.local/share/applications/` 下的用户态无损修复方案。
  [INFO ] IME014 检测到已弃用的 `~/.pam_environment` 文件
```

---

## 核心特性

- **38 项结构化体检规则（`imedoc doctor [--json] [--markdown] [--html report.html] [--format sarif]`）与实时状态看板（`imedoc status`）**：覆盖旧版 `fcitx4`/`sogoupinyin` 残留、IBus/Fcitx5 双框架冲突与 GNOME `ibus-daemon` 崩溃循环免 sudo 自动修复（`IME002`）、`im-config` 不一致、GNOME Wayland 协议与 Kimpanel 扩展/插件禁用检测（`IME025`）、`*-flags.conf` Wayland Ozone 冲突（`IME026`）、高分屏 `PerScreenDPI=False` 候选框漂移（`IME027`）、KDE Plasma 6 `kwinrc` 虚拟键盘与旧全局 IM 变量弹窗（`IME020`/`IME022`）、无效 `fcitx5` / `GLFW_IM_MODULE` / `SDL_IM_MODULE` 变量（`IME021`/`IME024`）、Rime `*.custom.yaml` 静默语法坑（`IME023`）、任意严格 Snap 沙箱门户桥接（`IME035`）、Ubuntu 24.04 `librime < 1.16` 左右键逐字移动光标（`IME036`）、可见拼音编辑光标（`IME037`）、Rime 嵌套子目录/缺失方案导致只出下划线不出汉字（`IME038`）、Flatpak/Bottles 透传（`IME019`）与桌面应用兼容缺口。
- **自由组合装机、交互式向导与桌面级本地 Web UI（`imedoc setup` / `imedoc ui [--stop]`）**：
  - 支持通过 `--framework fcitx5|ibus --engine rime|pinyin --dict rime-ice|wanxiang|rime-frost --schema full|flypy|mspy|zrm|sogou` 自由搭配，也可启动终端交互向导（`imedoc setup -i`）或纯本地零外网请求 Web UI（`imedoc ui`，仅监听 `127.0.0.1`，支持应用菜单单实例复用、侧栏一键优雅退出面板与 `imedoc ui --stop`）。
  - 同时保留开箱预设：`gnome-ibus-rime`（Ubuntu GNOME Wayland 零坑稳妥版）、`fcitx5-rime`、`fcitx5-wanxiang`、`fcitx5-frost`、`ibus-frost`、`fcitx5-pinyin`、`ja-mozc`、`ko-hangul`，支持 `apt`/`pacman`/`dnf`/`rpm-ostree`/`zypper` 与 `--mirror` 国内镜像加速。
- **安全的用户态应用兼容修复（`imedoc fix`，覆盖 42 款应用，含严格 Snap 自动桥接）**：
  自动扫描并修复 **42 款中文敏感桌面应用**（VS Code deb/Snap/Flathub、Google Antigravity、Cursor、Windsurf、Kiro、Trae、Ghostty、Chrome、Chromium、Firefox Snap、GIMP Snap、Edge、Brave、Obsidian、思源笔记 SiYuan、Apifox、Postman、Discord、Slack、微信 Linux 版、QQ Linux、飞书、钉钉、哔哩哔哩、YesPlayMusic、Steam、Typora、Telegram、Zed、Sublime Text、WPS Office、JetBrains IDE 等，原生兼容严格 Snap `IBUS_USE_PORTAL=1` 桥接、Flatpak `--env=` 与 Bottles 容器穿透）。
  - 所有修改均落在用户目录（`~/.local/share/applications/`、`~/.config/environment.d/`），**绝不修改 `/usr/share/applications/`**，系统 `apt` 升级不覆盖；
  - 精准区分 **GNOME Wayland + Fcitx5**（通过 XWayland + 环境变量绕开 Mutter 缺陷）与 **KDE/Sway Wayland 或 IBus**（启用原生 `--enable-wayland-ime --wayland-text-input-version=3`）；
  - 严格幂等：重复执行 `imedoc fix` 零重复参数。
- **外观调优与词库运维（`imedoc tune` / `imedoc update`）**：
  支持一键调优横/竖排候选框、HiDPI 清晰字体（`PerScreenDPI=True`）、每页候选词数、小鹤/微软/自然码双拼（`--schema`）、万象开源长句语法模型（`--with-grammar`）及防 IDE 冲突快捷键（`--hotkey super+space`），并可随时安全热更新词库。
- **快照备份与无损回滚（`imedoc restore`）**：每次修改前自动落盘快照及 SHA-256 校验值，`imedoc restore latest` 一键还原。

---

## 反馈与共建

遇到尚未适配的软件、桌面环境或 Linux 发行版？
- **报障 / 新增应用适配**：运行 `imedoc doctor --json`，直接贴进 [GitHub Issue](https://github.com/haonan-ai/imedoc/issues/new/choose)；
- **使用交流 / 功能建议**：欢迎到 [GitHub Discussions](https://github.com/haonan-ai/imedoc/discussions) 留言。

---

## Linux 桌面装机第一天姊妹工具（三件套）

- **[`crispdesk`](https://github.com/haonan-ai/crispdesk)** — 零依赖 Linux 高分屏分数缩放发糊与中文字体渲染体检修复工具（28 条规则 / 28 款应用 + 离线 `calc` 缩放计算器 + 1px 清晰度验真卡 + SHA-256 回滚）；
- **[`dualbootdoc`](https://github.com/haonan-ai/dualbootdoc)** — 零依赖 Windows + Linux 双系统与笔记本休眠只读体检工具（25 条只读规则：8 小时时间差、NTFS 快速启动锁盘、BitLocker、GRUB/`systemd-boot`/UEFI `BootOrder`、蓝牙重配对、`s2idle`/合盖/NVIDIA 休眠）+ 安全 Windows `.reg` 生成器。

---

## 开源协议与合规说明

- **`imedoc` 本体采用 [MIT License](LICENSE) 开源。**
- `imedoc` **绝不打包或夹带**任何 GPL 词库文件、第三方闭源输入法二进制或商业模型权重。
- 执行 `imedoc setup` 时，所有系统包均通过 Ubuntu/Debian 官方 `apt` 源安装，开源 Rime 词库（如 `iDvel/rime-ice` [GPL-3.0]、`amzxyz/rime_wanxiang` [CC-BY-4.0]）在清晰展示上游出处与许可证后直接从上游官方仓库拉取。
