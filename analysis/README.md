# 分析ツール

生成したフォントの検査と比較に使う。リポジトリ直下から `uv run python analysis/<スクリプト>` で実行する。オプションはスクリプト冒頭の説明を参照。普段使う順番は[検証手順](../docs/検証手順.md)を参照。

| スクリプト | 用途 |
|---|---|
| `check_width_policy.py` | 両ウェイトの送り幅が方針どおりかを検査する |
| `build_version.py` | git の参照から、その版のフォントを生成する |
| `version_diff_report.py` | 版の違いを、変更の意味と優先度ごとにまとめる |
| `release_diff_report.py` | GitHub で公開したリリースどうしを比べる |
| `compare_builds_report.py` | 版どうしを GDI とブラウザーの描画で比べる |
| `win_clipping_report.py` | Windows の GDI で欠ける字を一覧する |
| `visualize_win_clipping.py` | GDI で欠ける様子を実測する（Windows 専用） |
| `cell_overflow_report.py` | セルからはみ出す字と、字面全体の範囲を調べる |
| `source_fix_report.py` | 漢字・かなの作り直しを前後で比べる |
| `cli_display_report.py` | CLI の表示を版ごとに並べる（見本は `cli_samples.json`） |
| `symbol_reference_report.py` | 記号の幅と字形を他のフォントと並べる |
| `compare_combining_marks.py` | 結合記号の位置と送り幅を Noto・M PLUS 1 Code と比べる |

元のフォント（M+・やさしさゴシック）と Utatane の字形は、直下の `glyph-compare.sh` で PDF に並べられる（Linux でビルドした `fontforge/` が必要）。
