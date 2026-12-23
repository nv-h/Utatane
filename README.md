# プログラミング用フォント Utatane

![Utatane の表示見本](screenshots/ss1.png)

（配色は [gruvbox-material](https://github.com/sainnhe/gruvbox-material) を使用）

## ダウンロード

[リリースページ](https://github.com/nv-h/Utatane/releases/latest)にビルド済みのフォントを配置しています。

## 概要

Ricty生成スクリプトをフォークして生成したプログラミング用の等幅フォント[Cica](https://github.com/miiton/Cica)からさらにフォークしたフォントです。
[Ubuntu Mono](https://font.ubuntu.com/) と
[やさしさゴシックボールドV2](https://booth.pm/ja/items/1833993) を合成して少し調整しています。

```
o Utatane
|\
* * Ubuntu Mono
 \
  * やさしさゴシックボールドV2
   \
    * M+ FONTS
```

## ビルド

### 依存関係
- FontForge（このリポジトリにサブモジュールとして含まれています。Windowsは公式ビルドを使用）
- [uv](https://docs.astral.sh/uv/)（fontTools などの Python 依存を `pyproject.toml` で管理）
- ビルドツール：cmake, ninja-build, build-essential
- 開発ライブラリ：libjpeg-dev, libtiff5-dev, libpng-dev, libfreetype-dev, libgif-dev, libgtk-3-dev, libxml2-dev, libpango1.0-dev, libcairo2-dev, libspiro-dev, libwoff-dev, python3-dev, gettext

### ビルド手順

```bash
git clone git@github.com:nv-h/Utatane.git
cd Utatane

# サブモジュールの初期化・取得
git submodule update --init --recursive

# 必要な依存関係のインストール（Ubuntu/Debian系の場合）
sudo apt-get install libjpeg-dev libtiff5-dev libpng-dev libfreetype-dev libgif-dev libgtk-3-dev libxml2-dev libpango1.0-dev libcairo2-dev libspiro-dev libwoff-dev python3-dev ninja-build cmake build-essential gettext

# Python依存（fontTools など）のインストール
uv sync

# FontForgeのビルド
cd fontforge
mkdir -p build
cd build
cmake -GNinja ..
ninja

# フォント生成（uv run 経由で ttx を PATH に入れる）
cd ../..
uv run ./fontforge/build/bin/fontforge -lang=py -script ./utatane.py
```

**Windows環境の場合:**

[FontForge のリリース](https://github.com/fontforge/fontforge/releases)から Windows 版（64bit）をインストールして使います。

```ps1
uv sync
# 既定のインストール先を使用する場合
uv run 'C:\Program Files\FontForgeBuilds\bin\fontforge.exe' -lang=py -script .\utatane.py
```

### オプション
- `--no-fit-win-metrics`：Windows（GDI）で欠けないようにする縮小をせず、元の字形のまま生成します。
  既定では、行の上下（usWinAscent / usWinDescent）からはみ出すベトナム語の大文字などを縮めて収めています。
- `--ttf-hinting`：TrueType のヒンティング命令を自動生成して付けます（既定は付けません）。
- `--keep-unused-glyphs`：文字からも置換からも届かないグリフを、取り除かずに残します。

### 生成確認
生成が成功すると、`dist/`ディレクトリに以下のファイルが作成されます：
- `Utatane-Regular.ttf` （約4MB）
- `Utatane-Bold.ttf` （約4MB）

## Rictyからの変更点

* 英数字に Ubuntu Mono を使用しています
* それ以外の文字に やさしさゴシックボールドV2 を使用しています
  * 漢字は、やさしさゴシックボールドV2 と同じ作り方（M+ 1m を少し縮めて角を丸める）で M+ 1m から作り直したものを使用しています
* 漢字の異体字シーケンス（IVS）263件に対応しています（アプリ側の対応も必要です）
* 罫線素片128字と点字256字をすべて半角で収録しています（M+ 1m に無い罫線と点字は図形として描いています）
* 非HiDPI（非Retina）のWindowsでも文字が欠けません


## バリエーション

| ファイル名                  | 説明     |
| ----                        | ----     |
| Utatane-Regular.ttf         | 通常     |
| Utatane-Bold.ttf            | 太字     |

斜体はおかしくなるので未対応。

## 開発者向け情報

| 場所 | 内容 |
| ---- | ---- |
| `utatane.py` | フォント生成の本体 |
| `sourceFonts/` | 合成元のフォント |
| `dist/` | 生成したフォントの出力先 |
| `test/` | 生成したフォントの検査 |
| [`analysis/`](analysis/README.md) | 検査と比較のツール |
| [`docs/`](docs/README.md) | 仕様、検証手順、調査の記録 |

### スクリーンショット
このページの画像は、生成したフォントから次のコマンドで作り直せます（Edge か Chrome が必要です）。

```bash
uv run python screenshots/make_screenshot.py
```

### リントと整形
Python の依存は `pyproject.toml` と `uv.lock` で管理しています。リンター・フォーマッターの ruff も開発用依存に含まれています。

```bash
uv sync
uv run ruff check
uv run ruff format
```

## ライセンス

フォント本体は、[Ubuntu Font License](https://ubuntu.com/legal/font-licence)で、生成スクリプトなどはMITライセンスとしています。


## 謝辞

Utataneフォントの合成にあたり[フォーク元のCicaフォント作成者](https://github.com/miiton)に感謝します。
また、以下の素晴らしいフォントを作成してくださった方々もありがとうございます。ありがたく使わせていただきます。

- [Ubuntu Font Family](https://font.ubuntu.com/)
- [やさしさゴシックボールドV2](https://booth.pm/ja/items/1833993)
- [M+ FONTS](https://mplusfonts.github.io/)
