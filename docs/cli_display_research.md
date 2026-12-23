# CLI・LLM ツールの凝った表示と Utatane（2026-12-23 調査）

Polars・pip・tqdm・winget・Claude Code・Codex CLI などの表示が、Utatane の版ごとにどう見えるかを調べ、改善案をまとめた。

比較の HTML（`tmp/cli-display/cli_display.html`）の作り方:

```bash
uv run python analysis/cli_display_report.py \
    --version v1.1.0=tmp/releases/Utatane_v1.1.0 \
    --version v1.2.1=tmp/releases/Utatane_v1.2.1 --version 今回=dist
```

見本は `analysis/cli_samples.json`。「実出力」はライブラリを動かして採ったもの、「公式ソース・スナップショット」は各リポジトリから抜いたもの、「再現」は記号を確かめたうえで手で組んだもの。

## どんな文字が使われているか

| 表示 | 使う文字 | 例 |
|---|---|---|
| 表 | 細い罫線、`┆ ╞ ═ ╡`、`╌` | Polars、DuckDB |
| 表（太線・二重線・角丸） | `┏ ┳ ╇ ┩`、`╔ ╦ ╗`、`╭ ╮ ╰ ╯`、`╷ ╵ ╺ ╸` | Rich |
| 進捗（線） | `━ ╸ ╺` | pip、Rich |
| 進捗（1/8 ブロック） | `▏▎▍▌▋▊▉█`、`░ ▒` | tqdm、winget、Codex のコンテキスト残量 |
| スピナー | 点字 `⠋⠙⠹…`、`⣾⣽⣻…`、`◐◓◑◒`、`· ✢ ✳ ✶ ✻ ✽` | cli-spinners、Bubble Tea、opencode、Claude Code |
| 角丸の枠 | `╭ ╮ ╰ ╯` | Codex、Gemini CLI、btop、Rich のトレースバック |
| 状態の印 | `✓ ✔ ✗ □ ☐ ☒ ● ○ • └ ⎿ ⏺ ❯ › ✦ ⊶ ✱ ⚙ ⚠ △ ▣` | LLM の CLI 全般 |
| 絵文字以外のロゴ | 1/4 ブロック `▐▛▜▌▝▘▙▟` | Claude Code、Gemini CLI |
| グラフ | 点字、`■`、`▁▂▃▄▅▆▇█` | btop、plotext、Codex |

winget は VT が有効なら 1/8 ブロック、無効なら `█` と `▒` で描く（`ExecutionProgress.cpp`）。

## 版ごとの結果（Regular）

| | v1.0.6 | v1.0.8 / 1.0.9 | v1.1.0 | v1.2.0 | v1.2.1 | v1.3.2 | 今回 |
|---|---|---|---|---|---|---|---|
| 罫線の幅 | 全角 | 全角 | 全角 | 半角 | 半角 | 半角 | 半角 |
| ブロック要素の幅 | 全角 | 全角 | 半角 | 半角 | 半角 | 半角 | 半角 |
| `░▒▓` の幅 | 中身が空 | 全角 | 全角 | 全角 | 全角 | 全角 | **半角** |
| 縦線のつながり（行間なし） | 切れる | 切れる | 60 ずれる | 20 ずれる | 60 ずれる | つながる | つながる |
| 罫線素片（全128字） | 36 | 105 | 105 | 105 | 105 | 105 | 105 |
| 点字（全256字） | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- v1.0.7 はフォントの添付が無い。v1.3.2 は GitHub で公開していない（タグから作った）
- v1.0.6 は `╭ ▀ ║ ┆` などが登録だけあって輪郭が無い。別のフォントで補われないので、空白になる
- 「60 ずれる」版は、`│` を縦に並べると GDI では 20px 以上で行ごとに1〜2px 切れる（v1.1.0 と v1.2.1 で確認。v1.2.0・v1.3.2・今回は 16〜40px で切れない）
- Polars・tqdm・pip・winget は、今回の版でほぼ崩れない。残るのは Polars の `UTF8_FULL` の `╌` と、pip の `╺`

## どこで効くか

Windows Terminal（1.21 以降の `font.builtinGlyphs`）と VS Code の端末（`terminal.integrated.customGlyphs`）は、既定で罫線素片とブロック要素を自前で描く。ここではフォントの罫線は使われない。
フォントの罫線が効くのは、エディターに貼ったログ、Markdown のコードブロック、Jupyter、ブラウザー、メモ帳など。点字・矢印・状態の印は、上の2つの公式の説明では自前で描く対象に挙がっていないので、端末でもフォントの出来が見える。

## 対応の状況（2026-12-24）

- **済み**: 1（罫線23字）と 2（点字256字）。`box_braille.py` で描いている。この文書の表と「無い字」の数は、足す前のフォントのもの
- **保留**: 3（記号の幅）。今の幅は旧 M+ 1m と揃っているが、端末のセル幅とは食い違う字がある。半角の派生（Console）なら文章用の見た目を変えずに済む一方、エディターと端末で別のフォントを設定する手間が増える。どちらにするかは後で決める
- **見送り**: 4（LLM の CLI の記号）。単独で出る記号なので、別のフォントで補われても崩れは小さい。足すなら、画面に出続ける `❯ ⎿ ⏺ ⏵` から

## 目指す形

**「日本語と CLI の出力を、同じ1:2のマス目で崩さずに読めるフォント」**にするのがよい。罫線を半角にした v1.2.0 からの流れの延長で、残りは「欠けている字」と「端末のセルに合わない記号」の2つ。

### 1. 罫線素片の残り23字を足す（最優先・済み）

`╌╍╎╏╭╮╯╰╱╲╳╴╵╶╷╸╹╺╻╼╽╾╿`

- `╭╮╯╰` は Codex・Gemini CLI・btop・Rich で使われている。今は別のフォントの角が混ざり、線の位置と太さが合わない
- 調べた HackGen・PlemolJP・UDEV Gothic（と各 Console 版）は、どれも128字すべてを持つ
- M+ 1m には無いので、図形として描く。Regular の線は太さ 46（細）/ 146（太）、中心は x=250・y=300、範囲は 0〜500・-200〜800。Bold は M+ Bold の線に合わせる

### 2. 点字256字を足す（最優先・済み）

- cli-spinners・Bubble Tea・opencode のスピナーと、btop・plotext のグラフで使う。HackGen・PlemolJP・UDEV Gothic は持っていない（Sarasa Term J と Cascadia Mono は256字すべてを半角で持つ）
- 2×4 の丸を並べるだけで作れる。点の間隔をセルをまたいで等しく（横 250、縦 250）すると、グラフの線が均一につながる

### 3. 端末で1セルになる記号を半角にする（保留）

端末では1セルなのに全角の記号が171字残っていて、次の文字と重なる（`✔Investigate`、`☐テスト`、`↓1.2k`）。参考フォントの実測（下の「参考フォントとの比較」）に合わせ、次のように分ける。

| | 字 | 案 |
|---|---|---|
| Shift_JIS に無く、参考フォントの多数が半角（101字） | `✓ ✔ ✗ ✘ ↵ ⋮ ⋯ ⌘ ⌥ ▶ ◀ ↔ ⇧ ♠` など | 既定で半角 |
| 参考フォントでは割れているが、CLI でよく使う（4字） | `☐ ☑ ☒ ✖` | 既定で半角 |
| Shift_JIS にあり、参考フォントの多数が半角（23字） | `← ↑ → ↓ ■ □ △ ▼ ◆ ○ ◎ ● ⇒ ‥` など | 既定は全角のまま。半角にした派生（例: Utatane Console）を出す |
| 残り（43字） | `※ ℃ ★ ☆ ♂ Ⓒ ☗` など | 全角のまま |

### 4. LLM の CLI が使う記号を足す

1. `❯ ⎿ ⏺ ⏵ ⏸ ✢ ✳ ✶ ✻ ✽ ✦ ✱ ⊶ ⚠ ⚙ ▣`
2. `◐ ◑ ◒ ◓ ◔ ◕ ◉ ◈ ◜ ◝ ◞ ◟ ▰ ▱ ◰ ◱ ◲ ◳ ↻ ⎇` ほか、調べたツールで使われている残り

どちらも半角。入手元は下の節のとおり。1 と 2 の作業より後でよい。

### 5. しないほうがよいこと

- 絵文字（`✅ ❌ 🚀`）を入れる: OS の色付き絵文字に任せたほうが期待どおりに見える
- 既定の版に Nerd Fonts の記号を入れる: 字数とファイルの大きさが増える。要望があれば派生にする
- 行の高さを変えて罫線をつなげる: v1.2.0 で試して v1.2.1 で戻している。今の 800/-200 と字形の位置で正しくつながっている

## 参考フォントとの比較

字形と幅を並べた HTML は `analysis/symbol_reference_report.py` で作る（`tmp/cli-display/symbol_reference.html`）。

### 収録と幅（Regular、半角 = 1）

| フォント | 罫線128字 | `╭ ╌ ╺` | 点字256字 | 足りない記号95字のうち | `→ ■ ●` | `✓` | `☐` |
|---|---|---|---|---|---|---|---|
| Utatane（今回） | 105 | — | 0 | 0 | 2 | 2 | 2 |
| M+ 1m・1mn・1p・2m（旧ライセンス） | 105 | — | 0 | 0 | 2 | 2 | 2 |
| **M PLUS 1 Code 1.100（OFL）** | **128** | **1** | 0 | 0 | — | — | — |
| Cica 5.0.3 | 128 | 1 | 0 | 65 | 1 | 2 | 2 |
| HackGen 2.10.0 / Console | 128 | 2 / 1 | 0 | 59 | 2 / 1 | 2 | 2 |
| PlemolJP 3.1.0 / Console | 128 | 2 / 1 | 0 | 58 | 2 / 1 | 1 | — |
| UDEV Gothic 2.2.0 / JPDOC | 128 / 32 | 1 / — | 0 | 35 | 1 / 2 | 1 | — |
| Moralerspace Neon HW 2.0.0 | 87 | `╭` は 2 | 0 | 68 | 1 | 1 | 1 |
| Sarasa Term J 1.0.44 | 128 | 1 | 256 | 94 | 1 | 1 | 1 |
| DejaVu Sans Mono 2.37 | 128 | 1 | 0 | 75 | 1 | 1 | 1 |

M+ 1p の幅は比例幅なので、旧 M+ の行の幅は等幅の 1m のもの。「足りない記号95字」は、調べた CLI のソースと見本で使われていて Utatane に無い字（罫線・点字と、全角の絵文字を除く）。

- 新しい M PLUS は、罫線を128字に増やして半角にした。矢印・`■`・`✓` などの記号は入っておらず、記号の幅の手本にはならない
- 旧 M+ のどの書体にも、足りない字は1つも無い
- 多くのフォントが、記号を半角にした版と全角にした版の2つを出している。HackGen と PlemolJP は全角が標準で Console が半角、UDEV Gothic は半角が標準で JPDOC が全角
- `① Ⅰ ❶ ℃` などは半角の版でも全角のままのものが多い

### ライセンス

Utatane は Ubuntu Mono を含むため、[Ubuntu Font Licence 1.0](https://canonical.com/legal/font-licence) で配布している。その4条は「改変版も含め全体をこのライセンスだけで配布する」ことを求める。
[SIL OFL 1.1](https://openfontlicense.org/open-font-license-official-text/) の5条も同じことを OFL について求める。文面どおりに読むと両方は満たせないので、**OFL のフォントから字形を取り込むのは避ける**（法律の専門家の判断ではない）。幅や比率を参考にするのは、字形の取り込みとは別。

| 入手元 | ライセンス | 使えるか |
|---|---|---|
| 旧 M+（063a など） | M+ FONTS License（制限なし） | 使える。ただし足りない字は無い |
| DejaVu Sans Mono / Sans 2.37 | Bitstream Vera（改変・合成可。著作権表示が要る。改変版の名前に Bitstream / Vera を使わない）。DejaVu の追加分はパブリックドメイン | **第一候補** |
| Hack 3.003 | MIT と Bitstream Vera | 使えるが、DejaVu Sans Mono より字が少ない |
| M PLUS 1 Code、PlemolJP、UDEV Gothic、Moralerspace、Noto Sans Symbols 2、JetBrains Mono、Cica（配布物） | OFL | 字形は取り込まない |
| MS ゴシック、BIZ UDゴシックなど Windows 付属のもの | Microsoft の使用許諾 | 使わない |

Cica も記号に Hack と DejaVu Sans Mono を使っている。

### 足りない字をどこから取るか

| 字 | 入手元 | 合わせる先 |
|---|---|---|
| 罫線23字 | 図形として描く。DejaVu にもあるが、線の太さが違う（`─` は約69。Utatane は 46） | 太さは今の罫線（Regular 46 / 146、Bold 60 / 180）。破線の割り方や角の丸みは M PLUS 1 Code・Cica などを参考にする |
| 点字256字 | 図形として描く。DejaVu Sans にはあるが比例幅で、Mono には無い | 2×4 の丸、幅1セル（Sarasa・Cascadia と同じ） |
| 足りない記号95字のうち75字 | DejaVu Sans Mono を約0.83倍にして半角へ | 幅は1セル |
| `⁜ ⊶ ⊷ ⋱ ⎇ ☱ ☲ ☴ ⟳`（9字） | DejaVu Sans を半角に収める | 幅は1セル |
| `⎿ ⏺ ⏵ ⏸ ⓘ ⤢ ⦿ ⬝ ⬥ ⬩ ⬪`（11字） | 描く。`⏺` は `●`、`⏵` は `▶`、`⬥` は `◆` から作れる。`⎿` は罫線の `└` と同じ太さの線 | `⎿ ⏺ ⏵ ⏸` は1セル（Sarasa と同じ） |
| 半角にする既定の105字 | 98字は DejaVu Sans Mono にある。残り7字（`℉ ∰ ⋮ ⚮ ⚯ ⨁ ⨂`）は DejaVu Sans にある | 線の太さが Utatane の英数字に合うかを見て、今の M+ 由来の字形を縮めるかを決める |

DejaVu Sans Mono の記号は、並べるとやや低い位置に小さめに入っている。取り込むときは、上下の中心を Utatane の英数字に合わせて直す必要がある。

## 限界

- 比較はブラウザーの描画。「端末」の表示はセルの位置に置いて模したもので、端末ごとの切り抜きや縮小は再現していない
- 東アジアの幅が A の字を2セルとして扱う設定の端末（Vim の `ambiwidth=double` など）では、3 の評価は逆になる
- Claude Code は公開ソースが無い。ロゴは実行ファイル 2.1.357 内の文字列で確かめたが、`⏺ ⎿ ✢` などの記号と配置は手での再現

## 出典

- ソース: [openai/codex](https://github.com/openai/codex)（11be221）、[google-gemini/gemini-cli](https://github.com/google-gemini/gemini-cli)（2c4e541）、[anomalyco/opencode](https://github.com/anomalyco/opencode)（0ba8cb0）、[microsoft/winget-cli](https://github.com/microsoft/winget-cli)（3cd3092）、[aristocratos/btop](https://github.com/aristocratos/btop)、[charmbracelet/bubbles](https://github.com/charmbracelet/bubbles)、[jesseduffield/lazygit](https://github.com/jesseduffield/lazygit)
- 実出力: polars 2.2.0、duckdb 2.0.1、tqdm 4.70.2、rich 15.0.0、pip 26.3.1、plotext 5.3.2
- [Windows Terminal Preview 1.21](https://devblogs.microsoft.com/commandline/windows-terminal-preview-1-21-release/)、[VS Code: Terminal Appearance](https://code.visualstudio.com/docs/terminal/appearance)
- Claude Code のスピナー: [Reverse Engineering Claude's ASCII Spinner Animation](https://medium.com/@kyletmartinez/reverse-engineering-claudes-ascii-spinner-animation-eec2804626e0)、[`✳` が Windows で2セルになる報告](https://claudeissues.com/issue/76424-spinner-glyph-u-2733-renders-double-width-on-windows-shifting-the-whole-status-l)
