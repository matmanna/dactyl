<p align="center">
  <img src="brand/app-icon-wave.svg" width="128" alt="Dactyl のマスコット：青から桃色のグラデーションのタイルに乗った白い小さな翼竜">
</p>

<h1 align="center">dactyl</h1>

<p align="center"><em>コーディングエージェント向けのオープンソースのターミナルマルチプレクサ。Herdr の土台と Rex の流儀に沿い、あなたの作業の流れも大事にします</em></p>

<p align="center">
  <a href="https://dactyl.fly">ドキュメント</a> |
  <a href="DESIGN.md">設計</a> |
  <a href="https://github.com/matmanna/dactyl">GitHub</a> で ⭐ をもらえると嬉しいです！:D
</p>

<p align="center"><a href="README.md">English</a> | <a href="README.zh-CN.md">简体中文</a> | <a href="README.ja.md">日本語</a> | <a href="README.pt-BR.md">Português (Brasil)</a> | <a href="README.es.md">Español</a></p>

手元のマシンとリモートのマシンで複数のコーディングエージェントを動かす人のためのデスクトップターミナルです。Herdr のサーバーを土台にし、Rex のようなシンプルさと完成度を、オープンソースで目指しています。現在はベータ版です：[動くもの](https://dactyl.fly/compare)と[まだないもの](https://dactyl.fly/roadmap)。

<p align="center">
  <a href="https://youtu.be/oC3T5oFub-k"><img src="brand/film-thumbnail.webp" width="100%" alt="光るピクセルで描かれた眠る Dactyl のマスコットと、YouTube の再生ボタン"></a>
</p>

<p align="center"><a href="https://youtu.be/oC3T5oFub-k">60 秒の紹介動画を見る</a></p>

## インストール

Linux と macOS：

```sh
curl -fsSL https://get.dactyl.fly | sh
```

更新は `dactyl update` で行います。

<details>
<summary>Linux</summary>

- x86_64 または 64 ビット ARM。glibc 2.35 以降と Vulkan ドライバーが必要です
- 上のコマンドは一人のユーザー向けにインストールします。apt と dnf のパッケージはシステム全体向けで、apt または dnf が更新します
- [ほかに必要なもの](https://dactyl.fly/start#what-you-need)

</details>

<details>
<summary>macOS</summary>

```sh
curl -fsSL https://get.dactyl.fly | sh
```

- そのあと、ホームフォルダーの Applications フォルダー、または Spotlight から Dactyl を開きます
- Apple シリコン、macOS 12 以降
- Apple のコマンドラインツール（`xcode-select --install`）が必要です。python 3 も含まれます
- 一人のユーザー向けにインストールします
- [そこで何がインストールされ、何が足りないか](services/install/README.md#macos-apple-silicon)

</details>

<details>
<summary>Windows</summary>

```sh
powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"
```

- そのあと、スタートメニューから Dactyl を開きます
- x86_64。`ssh-keygen` のために OpenSSH クライアントが必要です
- ウィンドウと dactyl-core が入ります。Windows の `dactyl` には `update` しかありません：エージェントのフック、`rex` コマンド、lua、プラグイン、ブラウザーペインはありません。ポート一覧とデスクトップ通知もありません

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

NixOS または Home Manager では、`github:matmanna/dactyl` を `dactyl` という名前の flake input として追加し、次を書きます：

```nix
imports = [ inputs.dactyl.nixosModules.default ]; # homeModules.default for home-manager
programs.dactyl.enable = true;
```

- flakes を有効にする必要があります
- このモジュールはパッケージをインストールするだけです（NixOS では `hardware.graphics` も有効にします）。あなたの設定は何も書き込みません
- `programs.dactyl.package` で別のビルドを選べます：flake のパッケージにある `dactyl-source-core` は、dactyl-core をソースからビルドします。ウィンドウアプリは常に配布元のバイナリです。その中の、`clients/linux/setup/names.json` に載っている文字列と画像は置き換えられます
- NixOS 向けです。ほかの環境ではウィンドウがグラフィックドライバーを見つけられないため、別の方法を使ってください

</details>

## できること

<table width="100%">
<tr><td width="50%" valign="top"><img src="site/img/09-notification.gif" width="100%" alt="エージェントに許可が必要だという通知が出て、クリックするとそのペインが開く"></td><td width="50%" valign="top"><img src="site/img/03-activity.gif" width="100%" alt="activity 画面にエージェントが並び、クリックで二つのセッションを行き来する"></td></tr>
<tr><td width="50%" valign="top"><b>対応待ち。</b>すべてのペイン、タブ、セッションに、エージェントが作業中か、待機中（ブロック）か、失敗か、完了かが表示されます。通知をクリックするとそのペインが開きます。</td><td width="50%" valign="top"><b>activity（アクティビティ）。</b>対応が必要、作業中、または終わったばかりのエージェントだけを表示します。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/07-sidebar.gif" width="100%" alt="エージェントが許可を求めてアイコンが跳ねると、サイドバーのセッションに寄り、サイドバーが閉じてタブがバーに移る"></td><td width="50%" valign="top"><img src="site/img/11-restart.gif" width="100%" alt="Dactyl のウィンドウを閉じてもターミナルは動き続け、サーバー停止後にはエージェントが再開し、登録したプログラムがもう一度起動する"></td></tr>
<tr><td width="50%" valign="top"><b>サイドバー。</b>すべてのマシンのセッションとそのタブ。閉じるとタブはバーに移ります。</td><td width="50%" valign="top"><b>再起動。</b>ウィンドウを閉じてもターミナルは動き続けます。サーバーの再起動後、エージェントは再開し、ほかのプログラムはルールに従って起動し直します。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/02-command-palette.gif" width="100%" alt="コマンドパレットに入力すると一覧が zoom pane に絞られ、一つのペインがウィンドウいっぱいになる"></td><td width="50%" valign="top"><img src="site/img/01-panes.gif" width="100%" alt="ペインの境界線をドラッグし、二つのペインを入れ替えて元に戻す"></td></tr>
<tr><td width="50%" valign="top"><b>コマンドパレット。</b>すべてのコマンド、セッション、設定を一つの入力欄から。</td><td width="50%" valign="top"><b>ペイン。</b>境界線をドラッグしてサイズを変え、ハンドルでペインをドラッグして入れ替えます。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/10-appearance.gif" width="100%" alt="コマンドパレットからウィンドウがダークからライトに切り替わり、また戻る"></td><td width="50%" valign="top"><img src="site/img/05-ports.webp" width="100%" alt="セッションが待ち受けているポートの一覧"></td></tr>
<tr><td width="50%" valign="top"><b>見た目。</b>dark、charcoal、night、mocha、light。Herdr のレイアウト、テーマ、mod も使えます。</td><td width="50%" valign="top"><b>ポート。</b>セッションが待ち受けているポートを、開く、コピーする、転送する。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/04-glass.webp" width="100%" alt="デスクトップが透けて見える半透明のウィンドウ"></td><td width="50%" valign="top"><img src="site/img/12-worktrees.gif" width="100%" alt="worktree の一覧から新しい git ブランチ用のセッションを作り、そのあと削除する"></td></tr>
<tr><td width="50%" valign="top"><b>すりガラス。</b>デスクトップが透けて見えます。</td><td width="50%" valign="top"><b>git worktree。</b>ブランチごとに一つのセッションを、一つの一覧から作成・削除します。サイドバーでは各リポジトリの下に並びます。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/14-shortcuts.gif" width="100%" alt="設定からショートカット一覧を開き、ペイン分割で絞り込む"></td><td width="50%" valign="top"><img src="site/img/16-compat.webp" width="100%" alt="スマートフォンとウィンドウが出入りする：Dactyl のウィンドウと Herdr のモバイル版、次に Rex のモバイル版、Herdr アプリ、dactyl-core と並ぶ Rex サーバー、最後にすべて同時"></td></tr>
<tr><td width="50%" valign="top"><b>キーボードショートカット。</b>Rex の主なショートカットは最初から使えます。設定にすべて一覧があり、そこから変更用のファイルを開けます。</td><td width="50%" valign="top"><b>Herdr や Rex と一緒に使える。</b>Dactyl のウィンドウ、Herdr アプリ、Herdr のモバイル版、dactyl-core、Rex サーバーを組み合わせられます。Rex のモバイル版はブリッジ経由で接続します。</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/13-custom-blocks.webp" width="100%" alt="ターミナルの横のペインに、Lua スクリプトが描いたデプロイ状況の画面"></td><td width="50%" valign="top"><img src="site/img/15-rex-cli.webp" width="100%" alt="dactyl コマンドでセッションを作り、入力して画面を読み取る。横では Lua スクリプトが二つのチェックをそれぞれのタブで実行する"></td></tr>
<tr><td width="50%" valign="top"><b>Rex のカスタムブロック</b> <i>[実験的]</i><b>。</b>自分の Lua スクリプトが描くペインで、Rex の <code>rex.block_type</code> で定義します。</td><td width="50%" valign="top"><b>Rex 互換の CLI とスクリプト</b> <i>[実験的]</i><b>。</b><code>dactyl</code> は Rex のコマンドを受け付け、Rex の Lua スクリプトを実行します。</td></tr>
<tr><td width="50%" valign="top"><img src="site/public/img/browser-split.webp" width="100%" alt="左にターミナル、右のペインに Web ページ"></td><td width="50%" valign="top"><img src="site/img/17-plugins.webp" width="100%" alt="dactyl plugin add でプラグインを入れたターミナル。その下でコーディングエージェントが作業し、右のペインにはプラグインのプルリクエスト一覧"></td></tr>
<tr><td width="50%" valign="top"><b>ブラウザーペイン。</b><code>dactyl browser localhost:3000</code>、または localhost のリンクを ctrl+クリックすると、ターミナルの横にページが開きます。タブがあり、設定でブラウザーと、専用のログインかあなたのブラウザーのログインかを選べます。</td><td width="50%" valign="top"><b>プラグイン</b> <i>[実験的]</i><b>。</b><code>dactyl plugin add owner/repo</code>、またはコマンドパレットの <code>Add plugin</code>（プラグインを追加）で、git リポジトリからブロックとコマンドを追加します。Rex 向けに書かれたプラグインが使えます。</td></tr>
</table>

## ベンチマーク

同じコンピューター上で、同じ負荷をかけた各サーバーの比較です。出力速度以外は低いほど良い値です。

| | dactyl | herdr | rex |
| --- | --- | --- | --- |
| 50 個のターミナルを開く | 0.22 s | 0.21 s | 1.34 s |
| 50 個のターミナルでのメモリ | 23 MB | 16 MB | 83 MB |
| 出力速度 | 51 MB/s | 44 MB/s | 51 MB/s |
| サーバーの再起動 | 56 ms | 70 ms | 237 ms |
| 再起動中もプログラムが動き続ける | はい | はい | いいえ |

## ドキュメントサイト

- `cd site && pnpm install`
- `pnpm dev --port 4173`
- `pnpm build` で静的ファイルが `site/dist/public` に出力されます

## 開発に参加する

- [ソースからのビルドと、各フォルダーの中身](https://dactyl.fly/contribute)
- チェックとプルリクエスト：[CONTRIBUTING.md](CONTRIBUTING.md)
- セキュリティの報告：[SECURITY.md](SECURITY.md)

## ライセンス

- MIT。`LICENSE` を参照してください
- `brand/icons/` と `clients/linux/icons/` にあるプログラムのロゴはそれぞれの所有者のもので、MIT ライセンスの対象外です
- Dactyl は、Herdr、Superlogical（Rex）、および紹介しているプログラムの開発元とは関係ありません
