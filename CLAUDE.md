# CLAUDE.md

このファイルは、このリポジトリでコードを操作する際のClaude Code (claude.ai/code)向けのガイダンスを提供します。

## プロジェクト概要

Utataneは、Ubuntu MonoとやさしさゴシックボールドV2を合成したプログラミング用等幅フォントです。FontForgeを使用してPythonスクリプトでフォント生成を行います。

## フォント生成アーキテクチャ

### フォント合成プロセス
1. **ベースフォント**: `sourceFonts/`ディレクトリの3つのフォントファミリを使用
   - Ubuntu Mono（欧文文字）: `UbuntuMono-Regular_modify.ttf`, `UbuntuMono-Bold_modify.ttf`
   - やさしさゴシックボールドV2（日本語文字）: `YasashisaGothicBold-V2_-30.ttf`, `YasashisaGothicBold-V2.ttf`
   - M+ 1m（罫線・ブロック要素）: `mplus-1m-regular.ttf`, `mplus-1m-bold.ttf`
   - 漢字: M+ 1m から作った `mplus-1m-regular-kanji.ttf`, `mplus-1m-bold-kanji.ttf`（`prepare_mplus_kanji.py`）

2. **文字種別処理**:
   - 欧文文字: Ubuntu Monoをそのまま使用
   - 全角文字: やさしさゴシックを縮小して配置（`JP_A_RAT`比率で縮小）
   - 半角カタカナ: やさしさゴシックを縮小して半角幅に調整
   - 罫線素片(`0x2500-0x257F`): M+フォントを使用、半角化処理。M+ に無い23字（`╌╍╎╏` `╭╮╯╰` `╱╲╳` `╴`〜`╿`）は `box_braille.py` で描く
   - 点字(`0x2800-0x28FF`): `box_braille.py` で描く（半角）
   - ブロック要素(`0x2580-0x259F`): M+フォントを使用

3. **幅調整**:
   - 全角文字: `WIDTH` (1000) の幅
   - 半角文字: `WIDTH//2` (500) の幅
   - フォントメトリクス: `ASCENT=800`, `DESCENT=200`

## ビルドコマンド

### FontForge のセットアップ
このプロジェクトでは、FontForgeをサブモジュールとして含んでいます。初回セットアップ時は以下を実行：

```bash
# サブモジュールの初期化・取得
git submodule update --init --recursive

# FontForge のビルド
cd fontforge

# ビルド依存関係の確認（Ubuntu/Debian系）
# 以下パッケージがインストールされていることを確認：
# libjpeg-dev libtiff5-dev libpng-dev libfreetype-dev libgif-dev 
# libgtk-3-dev libxml2-dev libpango1.0-dev libcairo2-dev 
# libspiro-dev libwoff-dev python3-dev ninja-build cmake build-essential gettext

# ビルドディレクトリ作成・設定
mkdir -p build
cd build
cmake -GNinja ..

# ビルド実行（約5-10分）
ninja

# ビルド完了後、実行可能ファイルの確認
ls -la bin/fontforge
./bin/fontforge --version
```

### フォント生成
`uv run` 経由で実行します。`uv run` が `.venv` の `ttx`（fontTools）を PATH に入れるため、FontForge から呼ぶ `ttx` が見つかります。`ttx` が無い場合、`utatane.py` は起動時に止まります。

```bash
# Python 依存（fonttools, matplotlib）のインストール
uv sync

# FontForge でフォント生成（Windows、64bit版インストーラーの既定の場所）
uv run 'C:\Program Files\FontForgeBuilds\bin\fontforge.exe' -lang=py -script .\utatane.py

# FontForge でフォント生成（Unix系、サブモジュール版）
uv run ./fontforge/build/bin/fontforge -lang=py -script ./utatane.py

# FontForge でフォント生成（Unix系、標準版）
uv run fontforge -lang=py -script ./utatane.py
```

### グリフ形状比較ツール
M+、やさしさゴシック、Utataneの3フォントでグリフ形状を詳細比較できます：

```bash
# 基本的な使い方（高影響グリフ32件）
./glyph-compare.sh

# カテゴリ指定
./glyph-compare.sh --category control --category currency

# 判定ロジック副作用の全184件
./glyph-compare.sh --priority all

# 特定グリフの詳細比較
./glyph-compare.sh --unicode U+2400 --unicode U+20A9

# テストファイルから選択
./glyph-compare.sh --from-testfile --section "日本語文字（ひらがな・カタカナ・漢字）"

# カテゴリ一覧
./glyph-compare.sh --list-categories
```

### 重要な実行時の注意
- `import fontforge`を含むPythonスクリプトは、必ず`fontforge -lang=py -script`で実行してください
- Unix系では`./fontforge/build/bin/fontforge`にサブモジュール（FontForge 20251009）からビルドした実行ファイルを使用
- Windowsでは FontForge 20251009 の公式ビルド（`C:\Program Files\FontForgeBuilds`）を使用

### 依存関係
- FontForge がサブモジュールとして含まれています（Unix系はビルドが必要）
- Python パッケージは `pyproject.toml` と `uv.lock` で管理し、`uv sync` でインストールします
  - `fonttools`: xAvgCharWidth 修正の `ttx`、分析スクリプト
  - `matplotlib`: グリフ形状比較用
  - `ruff`（開発用）: リンター・フォーマッター。`uv run ruff check` と `uv run ruff format` で実行（設定は `pyproject.toml` の `[tool.ruff]`。Markdown内のコードは整形しない）
- 生成されたフォントは`dist/`ディレクトリに保存されます

### テスト
```bash
# 生成済みフォント（dist/）のグリフ検査（FontForge の Python で実行）
fontforge -lang=py -script test/test_glyphs.py

# 送り幅の方針チェック（fontTools）
uv run python analysis/check_width_policy.py dist/Utatane-Regular.ttf dist/Utatane-Bold.ttf

# フォントバージョン間比較（FontForgeベース）
python test/font_compare.py --visual -f1 v1.2.1_Utatane-Regular -f2 v1.3.0_Utatane-Regular
```

## 重要な実装詳細

### フォント後処理（`post_process()`）
`post_process()`関数で座標値の最適化を実行:
- `removeOverlap()`: 重複する輪郭を削除
- `round()`: 座標を整数値に丸める  
- `is_quadratic = True`: TrueType の2次曲線へ書き出し前に変換する（書き出し時の変換に任せると、ごく小さい輪郭ができて残るため）
- `remove_degenerate_contours()`: 描画に寄与しない輪郭（点が2つ以下、または縦横2単位以下）を取り除く
- TrueType のヒンティング命令は付けない（以前は3次曲線のまま `autoInstr()` を呼んでいて何も生成されておらず、配布フォントは命令なしだった。それに合わせている）。`--ttf-hinting`（または `TTF_HINTING = True`）で `autoHint()` / `autoInstr()` を実行して付けられる

### 和文の字形の作り直し（漢字・Regular のかな）
`YasashisaGothicBold-V2_-30.ttf`（Regular）は V2 を FontForge の Change Weight（-30）で細くしたもので、画の継ぎ目にトンガリが出たり、画が欠けたり（ヅの点が1本無いなど）、V2 の角の丸みが消えたりしていました。FontForge の Change Weight やブール演算（`intersect()` など）では直せないので、字の縁からの距離の等高線で輪郭を作り直します（`outline_morph.py`。折れ線は FontForge の `simplify()` で曲線に当てはめ、形が変わらないかを確かめる）。
- 漢字（`prepare_mplus_kanji.py`）: V2 の漢字は M+ の Bold を em の中心付近（x 500, y 380）を基準に約0.976倍し、外側の角を半径約10で丸めたもの。M+ 1m から同じように作り、`sourceFonts/mplus-1m-{regular,bold}-kanji.ttf` に書き出す。Bold は M+ 1m Bold を縮めて半径10で丸める（V2 とほぼ同じ）。Regular は M+ 1m Regular を縮め、今の -30 と同じ太さになるよう3単位太らせ、半径8で丸める。`utatane.py` はやさしさゴシックにある漢字をこれで置き換える（`MPLUS_KANJI`）。jp04（JIS2004 字形）の置換先の字形（150字。cmap に無く GSUB でだけ届く）も、M+ の jp04 から同じように作り（漢字フォントに GSUB の jp04 を残す）、置換前の字から辿って置き換える（`jp04_alternates()`）
- Regular のかな系（`repair_regular_kana.py`）: V2 から一様に15単位削り（白い部分の角は尖らせる）、外側の角を半径8で丸めた形で、-30 のかな系を置き換える。結果の -30 をコミットしている
  - V2 には濁点・半濁点が本体と1つの輪郭につながっている字（げ・ぜ・ば・ぱ・ザ）があり、削るだけではつながったまま残る。作り直す前の -30（commit `f2eda0e`。濁点が別の輪郭）を手本に、つなぎ目で切り離す（`outline_morph.separate_strokes()`）。本体と濁点は手本の形に収め、半濁点の輪は手本に継ぎ目のトンガリがあるので、塊どうしの中間から15単位離す
- どちらも時間がかかる（漢字は数十分）ので、ソースや手順を変えたときに実行して結果をコミットする。当てはめの確かめ方（`outline_morph.check_fit()`。面積の差・範囲・線どうしの離れ `FIT_GAP`）だけを変えたときは、`prepare_mplus_kanji.py --recheck` で書き出し済みの漢字を確かめ直し、だめな字だけを折れ線に替えられる。漢字の対象（`KANJI_RANGES`）を広げたときは、`--add-missing` で書き出し済みのものに無い字だけを作って足せる。前後の比較は `uv run python analysis/source_fix_report.py`（`tmp/source-fix/source_fix.html`。-30 の修正前後と V2、漢字の置き換え前後と元の M+）

### 迷子の点（`remove_degenerate_contours()`）
`YasashisaGothicBold-V2_-30.ttf` には、作成時の FontForge の Change Weight（-30）で残った1点だけの輪郭が約7万5千個あります（元の `YasashisaGothicBold-V2.ttf` には無い。同じ処理で再現する）。描画はされませんが、グリフの範囲を押し広げ、ファイルを大きくするため、和文の取り込み時と後処理で取り除いています。

### 幅の調整とセルからのはみ出し
- `improved_width_adjustment()`: やさしさゴシックの字形を半角・全角の幅にするとき、左右の余白を元の比率で配る。片方の余白が負のときは比率が 0〜1 の外に出てグリフが遠くへ飛ぶので、幅の増減を左右に半分ずつ配る
- `apply_width_policy()`: 送り幅を `width_policy.expected_cells()` の方針に合わせる。方針が無い文字（東アジアの幅が A で M+ に無い ≦ ≧ など）も、ラテン文字以外で輪郭がセルからはみ出すものは、92% に縮めてセルの中央に収め直す（Ubuntu Mono 由来のはみ出しは意図したものなので残す）
- はみ出しの一覧と head の字面範囲（GDI の tmMaxCharWidth になる）は `uv run python analysis/cell_overflow_report.py`（`tmp/cell-overflow/cell_overflow.html`）で確認できます

### 罫線の不足分と点字（`box_braille.py`）
`post_process()` の中で、丸めと2次曲線への変換が済んだフォントに直接描きます（幅の調整や重なりの除去は通らない）。
- 線の太さ・中心・端は、フォントに入っている `─ ━ │ ┃` から読む。M+ 側の罫線を変えても、ずれずにつながる
- 角丸は半角セルに入る最大の円弧（線の中心で半径250）、点字は横2×縦4の丸（間隔250、直径は太い罫線の太さ）
- 斜線は斜めの隣のセルと同じ幅でつながるよう、セルの左右に少し（約30）はみ出す
- つながりと点の位置は `test/test_glyphs.py` で検査する

### 使われないグリフの除去（`prune_unused_glyphs.py`）
文字（cmap）からも GSUB の置換からも届かないグリフ（やさしさゴシックの縦書き用・旧字形のうち、置換の規則が無くなったものなど約1100個）を、生成後に fontTools の subset で取り除きます。描画はされませんが、head の字面範囲を広げ、ファイルを大きくするためです。名前・OS/2・Mac 用 cmap などは変えません。
- FontForge の Python には fontTools が無いので、`ttx` と同じ場所（uv の仮想環境）の Python で実行します
- 残すには `--keep-unused-glyphs` を付けて実行するか、`utatane.py` の `PRUNE_UNUSED_GLYPHS` を `False` にします

### 異体字シーケンス（`add_variation_sequences.py`）
M+ 1m にある異体字シーケンス（IVS。cmap format 14）286件のうち、jp04（JIS2004 字形）の置換先と同じ字形を指す263件を、生成後に fontTools で付けます。字形は jp04 用に作り直したものをそのまま使います。
- 付けていないもの: 字形が Utatane に無い17件（叉・咬・廻・釜・鍵 など16字）と、基本の字形をそのまま指す6件（対応が無くても同じ字形で表示される）

### xAvgCharWidth修正（`fix_xAvgCharWidth()`）
OS/2 の xAvgCharWidth を、`ttx`コマンドで半角幅（500）に書き換えます。`ttx`が失敗した場合はその場でエラーになります。
Windows の GDI は、日本語フォントで xAvgCharWidth が半角幅でないと、Shift_JIS で2バイトになる文字（かな・漢字、罫線・±・× など）をすべて xAvgCharWidth の2倍の幅で送るためです（500 にすると hmtx どおりに並ぶ）。FontForge が書く値は約870、以前コピーしていたやさしさゴシックの値は 463 / 510 で、どちらも GDI で間隔がずれます。

### Windows（GDI）で欠けないための縮小（`fit_within_win_metrics()`）
GDI は usWinAscent / usWinDescent（800 / 200）の外側を描かないため、その範囲からはみ出す入力可能な文字（ベトナム語の大文字など約400字）を、ベースラインと字面の中心を基準に等倍で縮めます。行の高さ（win の値）は変えません。
- 縮めずに元の字形のまま生成するには、`utatane.py` の `FIT_WIN_METRICS` を `False` にするか、`--no-fit-win-metrics` を付けて実行します（例: `uv run fontforge -lang=py -script ./utatane.py --no-fit-win-metrics`）
- はみ出しの一覧は `uv run python analysis/win_clipping_report.py`（`tmp/win-clip/win_clipping.html`）で確認できます

### 版の比較（`analysis/compare_builds_report.py`）
生成したフォントの版どうし（例: 変更前・今回・`--ttf-hinting` 版）を、GDI の描画（グレースケール / ClearType、サイズ別、差分つき）・ブラウザーの描画・字形が変わった文字で比べる HTML を作ります。
`uv run python analysis/compare_builds_report.py --variant 変更前=<dir> --variant 今回=<dir> --output tmp/compare/compare.html`

### 版ごとの差分（`analysis/version_diff_report.py`）
並べた版の隣どうし（例: v1.2.1 → v1.3.2 → 今回）を比べ、入力できる文字の変化を「変更の意味」と「確認の優先度」ごとにまとめた HTML を作ります（`tmp/version-diff/version_diff.html`）。
- 変更の意味は、旧と新の輪郭・送り幅・セルや win の範囲との関係から判定します（例: win からはみ出していた文字が等倍に縮んで収まった →「Windows で欠けないよう縮めた」）。セルや win からはみ出すようになった、送り幅が方針と合わなくなった、文字が消えた、は「退行の疑い」として分けます
- 優先度: 高 = 退行の疑い、または ASCII・Shift_JIS で表せる文字の見た目・送り幅の変化 / 中 = そのほかの入力できる文字の変化・追加 / 低 = 見た目の変わらない変更・代替字形・使われないグリフ
- 分類ごとに「主な変化のパターン」（例: 送り幅 1000→500、左へ約25）と字数、旧・新・重ね合わせの図を出します。フォント全体の値（行の高さ・xAvgCharWidth・head の範囲など）の変化と、`--ref` を渡したときは間のコミットも出します
- 過去の版のフォントは `analysis/build_version.py` で git の参照から作れます（`tmp/versions/<参照>/`。git 管理外のソースフォントは今の `sourceFonts/` から補います）
- GitHub で公開したリリースどうしは `analysis/release_diff_report.py` で比べます（`tmp/version-diff/releases.html`）。gh でリリースの添付（.7z / .zip。7-Zip が要る）を `tmp/releases/` 以下にリポジトリ・タグごとに取り出し、公開日の順に隣どうしを比べ、リリースノートも出します。フォントを添付していないリリース（v1.0.7）は飛ばし、そのノートは次の版への組に入れます。`--since <タグ>` で範囲を絞り、`--current 今回=dist` で手元の版を最後に加えます

```bash
uv run python analysis/build_version.py Utatane_v1.3.2
uv run python analysis/version_diff_report.py     --version v1.2.1=dist/Utatane_v1.2.1 --version v1.3.2=tmp/versions/Utatane_v1.3.2 --version 今回=dist     --ref v1.2.1=Utatane_v1.2.1 --ref v1.3.2=Utatane_v1.3.2 --ref 今回=HEAD
uv run python analysis/release_diff_report.py --current 今回=dist
```

### デバッグモード
`DEBUG = True`に設定すると:
- 中間ファイル（`.sfd`, `.ttx`）が保持されます
- PDF形式の見本が生成されます

## ファイル構造
- `utatane.py`: メインのフォント生成スクリプト
- `width_policy.py`: 文字ごとの送り幅（セル数）の方針
- `prune_unused_glyphs.py`: 使われないグリフを取り除く後処理（fontTools）
- `add_variation_sequences.py`: 異体字シーケンス（IVS）を付ける後処理（fontTools）
- `box_braille.py`: M+ に無い罫線素片と点字を描く
- `outline_morph.py`: 輪郭を一様に削る・太らせる・角を丸める道具（距離の等高線）
- `prepare_mplus_kanji.py`: M+ 1m から漢字の輪郭を作る（`sourceFonts/mplus-1m-*-kanji.ttf`）
- `repair_regular_kana.py`: -30 のかな系を V2 から作り直す
- `sourceFonts/`: ソースフォントファイル
- `dist/`: 生成されたフォントの出力先
- `tmp/`: 一時ファイル保存先
- `fontforge/`: FontForgeのサブモジュール（リリース 20251009 のソースコード）
- `test/`: テスト関連ファイル
  - `font_disp.txt`: フォント表示テスト用の文字セット（欧文、日本語、罫線、ブロック要素等）
  - `font_compare.py`: 統一フォント比較ツール（FontForge/matplotlib両対応）
  - `compare_fonts_fontforge.py`: FontForgeベースの詳細比較ツール（文字幅・配置可視化）
  - `glyph_data_extractor.py`: グリフデータ抽出スクリプト（FontForge用）
  - `glyph_visualizer.py`: グリフ可視化スクリプト（matplotlib用）
  - `test_glyphs.py`: フォント表示テストスクリプト
- `glyph-compare.sh`: グリフ形状比較統合ツール（3フォント対応、PDF出力）

## 生成されるフォント
- `Utatane-Regular.ttf`: レギュラー体（Weight: 400）
- `Utatane-Bold.ttf`: ボールド体（Weight: 700）
