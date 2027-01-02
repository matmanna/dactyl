<p align="center">
  <img src="brand/app-icon-wave.svg" width="128" alt="Dactyl 吉祥物：蓝色到桃色渐变方块上的一只白色小翼龙">
</p>

<h1 align="center">dactyl</h1>

<p align="center"><em>面向编程 agent 的开源终端复用器，沿用 Herdr 的基础、Rex 的标准，并考虑你自己的工作流</em></p>

<p align="center">
  <a href="https://dactyl.fly">文档</a> |
  <a href="DESIGN.md">设计</a> |
  欢迎在 <a href="https://github.com/matmanna/dactyl">GitHub</a> 上点 ⭐！:D
</p>

<p align="center"><a href="README.md">English</a> | <a href="README.zh-CN.md">简体中文</a> | <a href="README.ja.md">日本語</a> | <a href="README.pt-BR.md">Português (Brasil)</a> | <a href="README.es.md">Español</a></p>

一个桌面终端，给在本机和远程机器上同时运行多个编程 agent 的人使用。它以 Herdr 的服务器为基础，目标是做到 Rex 那样的简洁和精致，并且开源。目前是测试版：[已经能用的](https://dactyl.fly/compare)和[还缺少的](https://dactyl.fly/roadmap)。

<p align="center">
  <a href="https://youtu.be/oC3T5oFub-k"><img src="brand/film-thumbnail.webp" width="100%" alt="睡着的 Dactyl 吉祥物，用发光像素绘成，带一个 YouTube 播放按钮"></a>
</p>

<p align="center"><a href="https://youtu.be/oC3T5oFub-k">观看 60 秒短片</a></p>

## 安装

Linux 和 macOS：

```sh
curl -fsSL https://get.dactyl.fly | sh
```

用 `dactyl update` 更新。

<details>
<summary>Linux</summary>

- x86_64 或 64 位 ARM，需要 glibc 2.35 或更新版本，以及 Vulkan 驱动
- 上面那行命令只为一个用户安装。apt 和 dnf 软件包为整个系统安装，并由 apt 或 dnf 更新
- [还需要什么](https://dactyl.fly/start#what-you-need)

</details>

<details>
<summary>macOS</summary>

```sh
curl -fsSL https://get.dactyl.fly | sh
```

- 然后从个人文件夹下的 Applications 文件夹打开 Dactyl，或用 Spotlight 打开
- Apple 芯片，macOS 12 或更新版本
- 需要 Apple 的命令行工具（`xcode-select --install`），其中带有 python 3
- 只为一个用户安装
- [那里会安装什么、还缺什么](services/install/README.md#macos-apple-silicon)

</details>

<details>
<summary>Windows</summary>

```sh
powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"
```

- 然后从“开始”菜单打开 Dactyl
- x86_64，以及用于 `ssh-keygen` 的 OpenSSH 客户端
- 它带有窗口和 dactyl-core。那里的 `dactyl` 只有 `update`：没有 agent 钩子、`rex` 命令、lua、插件或浏览器窗格。端口列表和桌面通知也没有

</details>

<details>
<summary>Debian、Ubuntu</summary>

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/dactyl.sources https://get.dactyl.fly/dactyl.sources
sudo apt update && sudo apt install dactyl
```

</details>

<details>
<summary>Fedora</summary>

```sh
sudo curl -fsSLo /etc/yum.repos.d/dactyl.repo https://get.dactyl.fly/dactyl.repo
sudo dnf install dactyl
```

</details>

<details>
<summary>Nix</summary>

```sh
nix profile install github:matmanna/dactyl
```

在 NixOS 上或使用 Home Manager 时，把 `github:matmanna/dactyl` 作为名为 `dactyl` 的 flake input 添加，然后：

```nix
imports = [ inputs.dactyl.nixosModules.default ]; # homeModules.default for home-manager
programs.dactyl.enable = true;
```

- 需要开启 flakes
- 这个模块只安装软件包（在 NixOS 上还会开启 `hardware.graphics`）。它不写入你的任何设置
- `programs.dactyl.package` 可以选择另一种构建：flake 软件包里的 `dactyl-source-core` 用源码构建 dactyl-core。窗口应用始终是其发布者的二进制文件。其中由 `clients/linux/setup/names.json` 列出的文本字符串和图片会被替换
- 为 NixOS 准备。在其他系统上窗口找不到你的显卡驱动，请改用其他安装方式

</details>

## 功能

<table width="100%">
<tr><td width="50%" valign="top"><img src="site/img/09-notification.gif" width="100%" alt="一条通知提示某个 agent 需要授权；点击后打开它的窗格"></td><td width="50%" valign="top"><img src="site/img/03-activity.gif" width="100%" alt="activity 视图列出各个 agent；点击可在两个会话间切换"></td></tr>
<tr><td width="50%" valign="top"><b>需要你处理。</b>每个窗格、标签页和会话都会显示它的 agent 是在工作、被阻塞、失败还是已完成。点击通知即可打开它的窗格。</td><td width="50%" valign="top"><b>activity（动态）。</b>只列出需要你处理、正在工作或刚刚完成的 agent。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/07-sidebar.gif" width="100%" alt="某个 agent 请求授权、图标跳动时，画面移向侧边栏中的会话，随后侧边栏关闭，标签页移到顶栏"></td><td width="50%" valign="top"><img src="site/img/11-restart.gif" width="100%" alt="关闭 Dactyl 窗口后终端继续运行；服务器停止后，agent 恢复，列出的程序重新启动"></td></tr>
<tr><td width="50%" valign="top"><b>侧边栏。</b>来自每台机器的会话及其标签页。关闭侧边栏后，标签页移到顶栏。</td><td width="50%" valign="top"><b>重启。</b>窗口关闭后终端继续运行。服务器重启后，agent 会恢复，其他程序按规则重新启动。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/02-command-palette.gif" width="100%" alt="在命令面板中输入，列表缩小到 zoom pane，让一个窗格占满窗口"></td><td width="50%" valign="top"><img src="site/img/01-panes.gif" width="100%" alt="拖动窗格分隔线，然后两个窗格互换位置再换回来"></td></tr>
<tr><td width="50%" valign="top"><b>命令面板。</b>在一个输入框里找到所有命令、会话和设置。</td><td width="50%" valign="top"><b>窗格。</b>拖动分隔线调整大小，或按住手柄拖动窗格来交换位置。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/10-appearance.gif" width="100%" alt="通过命令面板让窗口从深色切换到浅色再切回"></td><td width="50%" valign="top"><img src="site/img/05-ports.webp" width="100%" alt="一个会话正在监听的端口列表"></td></tr>
<tr><td width="50%" valign="top"><b>外观。</b>dark、charcoal、night、mocha 和 light。Herdr 的布局、主题和 mod 也能用。</td><td width="50%" valign="top"><b>端口。</b>查看会话在监听什么，可打开、复制或转发。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/04-glass.webp" width="100%" alt="半透明窗口，透出后面的桌面"></td><td width="50%" valign="top"><img src="site/img/12-worktrees.gif" width="100%" alt="从 worktree 列表为新的 git 分支创建会话，然后删除它"></td></tr>
<tr><td width="50%" valign="top"><b>毛玻璃。</b>桌面透过窗口显示出来。</td><td width="50%" valign="top"><b>git worktree。</b>每个分支一个会话，在同一个列表里创建和删除。每个会话在侧边栏中位于其仓库之下。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/14-shortcuts.gif" width="100%" alt="从设置打开快捷键列表，并筛选出分屏相关项"></td><td width="50%" valign="top"><img src="site/img/16-compat.webp" width="100%" alt="手机和窗口滑入滑出：Dactyl 窗口配 Herdr 手机端，然后是 Rex 手机端、Herdr 应用、与 dactyl-core 并存的 Rex 服务器，最后全部同时出现"></td></tr>
<tr><td width="50%" valign="top"><b>快捷键。</b>一开始就支持 Rex 的大部分快捷键。设置中列出全部快捷键，并可打开文件修改。</td><td width="50%" valign="top"><b>与 Herdr 和 Rex 协作。</b>可以混用 Dactyl 窗口、Herdr 应用、Herdr 手机端、dactyl-core 和 Rex 服务器。Rex 手机端通过桥接连接。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/13-custom-blocks.webp" width="100%" alt="终端旁的窗格里，由 Lua 脚本绘制的部署看板"></td><td width="50%" valign="top"><img src="site/img/15-rex-cli.webp" width="100%" alt="dactyl 命令创建会话、向其中输入并读取屏幕内容，旁边是一个 Lua 脚本在各自的标签页里运行两项检查"></td></tr>
<tr><td width="50%" valign="top"><b>自定义 Rex block</b> <i>[实验性]</i><b>。</b>由你自己的 Lua 脚本绘制的窗格，用 Rex 的 <code>rex.block_type</code> 定义。</td><td width="50%" valign="top"><b>兼容 Rex 的命令行和脚本</b> <i>[实验性]</i><b>。</b><code>dactyl</code> 接受 Rex 的命令，并运行它的 Lua 脚本。</td></tr>
<tr><td width="50%" valign="top"><img src="site/public/img/browser-split.webp" width="100%" alt="左侧是终端，右侧窗格里是网页"></td><td width="50%" valign="top"><img src="site/img/17-plugins.webp" width="100%" alt="终端中 dactyl plugin add 安装了一个插件，下方有一个正在工作的编程 agent，右侧窗格是插件列出的拉取请求"></td></tr>
<tr><td width="50%" valign="top"><b>浏览器窗格。</b><code>dactyl browser localhost:3000</code>，或按住 ctrl 点击 localhost 链接，会在终端旁打开页面。它有标签页，设置中可选择浏览器，以及使用独立登录状态还是你浏览器的登录状态。</td><td width="50%" valign="top"><b>插件</b> <i>[实验性]</i><b>。</b><code>dactyl plugin add owner/repo</code>，或命令面板中的 <code>Add plugin</code>（添加插件），从 git 仓库添加 block 和命令。支持为 Rex 编写的插件。</td></tr>
</table>

## 基准测试

同一台电脑上的各服务器，相同负载。除输出速率外，数值越低越好。

| | dactyl | herdr | rex |
| --- | --- | --- | --- |
| 打开 50 个终端 | 0.22 s | 0.21 s | 1.34 s |
| 50 个终端时的内存 | 23 MB | 16 MB | 83 MB |
| 输出速率 | 51 MB/s | 44 MB/s | 51 MB/s |
| 服务器重启 | 56 ms | 70 ms | 237 ms |
| 重启期间程序继续运行 | 是 | 是 | 否 |

## 文档站点

- `cd site && pnpm install`
- `pnpm dev --port 4173`
- `pnpm build` 将静态文件写入 `site/dist/public`

## 参与贡献

- [从源码构建，以及各文件夹里有什么](https://dactyl.fly/contribute)
- 检查和拉取请求：[CONTRIBUTING.md](CONTRIBUTING.md)
- 安全问题报告：[SECURITY.md](SECURITY.md)

## 许可证

- MIT，见 `LICENSE`
- `brand/icons/` 和 `clients/linux/icons/` 中的程序标志归各自所有者所有，不在 MIT 许可证范围内
- Dactyl 与 Herdr、Superlogical（Rex）以及其所展示程序的开发者没有关联
