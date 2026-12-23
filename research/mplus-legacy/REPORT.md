# M+ FONTS 旧ライセンス版の収録文字調査

調査日 2026年12月6日（2026年12月24日に再検証し、追記・修正した。末尾の「再検証」を参照）。対象は M+ FONTS PROJECT の成果物で、旧 `mplus` の許諾と由来を確認できるもの。公開された配布物、回収できた開発資料、Git の公開参照を対象とした。

> **`results/`・`work/` で始まるパスについて:** 計測結果（CSV）と取得したファイルは、作り直せるためリポジトリに含めていない。末尾の「採用元ファイルの入手と再現」の手順を実行すると、リポジトリ直下の `tmp/mplus-legacy/` 以下にできる。Git の参照とコミットの一覧は取得した時点のものになるため、件数がこの報告書より増えることがある。

## 結論

- **そのまま使える配布フォントの最大は8,559コードポイント、漢字5,297字。** 2019年4月の TESTFLIGHT 063a の M+ `1c`、`1p`、`2c`、`2p` が全ウェイトで同率。12月配布の OTF 2種と、作者が2024年8月4日に公開した **TESTFLIGHT 063b** も、対応書体の文字集合は063aと一致した。 [JAIST配布一覧](https://ftp.jaist.ac.jp/pub/osdn.net/mplus-fonts/62344/) · [作者の063b追加コミット](https://github.com/coz-m/MPLUS_FONTS/commit/b174f3a50eb60800bd033797d047887bad2b83f0)
- **編集用ソースでの最大は8,585コードポイント、漢字5,297字。** 旧ライセンス付き M+ 1p Glyphs 原本に、配布フォントに含まれない縦書き用記号26コードポイントが明示されている。Regular マスターから生成した検証用 OTF の `cmap` でも8,585件を確認した。 [Glyphs原本のZIP](https://ftp.jaist.ac.jp/pub/osdn.net/mplus-fonts/62344/mplus-1p-063-NO_REMOVE_OVERLAP.glyphs.zip) · 検証用OTF: `work/generated/mplus-1p-regular.otf`
- **Utataneの `-30` の比較元には、現行の M+ 1m Regular/Bold を継続使用できる。** `sourceFonts/mplus-1m-regular.ttf` と `mplus-1m-bold.ttf` は2019年のJAIST版063aとSHA256が一致し、063bの同名ファイルとも同一。1mは7,761コードポイントで、プロポーショナル版と漢字集合は同一。漢字収録数を増やす目的では1pへ変更しても増分はない。 比較CSV: `results/font_coverage.csv` · 対応する元ファイルとSHA256: `results/candidates.csv`

## 実測比較

「P/C」は `1p`・`2p`・`1c`・`2c` の28ファイル、「M/MN」は `1m`・`2m`・`1mn` の15ファイル。範囲表記はファミリー間の差を表す。

| 版・形式 | ファイル数 | Unicode P/C | Unicode M/MN | 漢字 | JIS 第1 | 第2 | 第3 | 第4 | グリフ P/C・M/MN | 配布条件 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 059 第三者保管 TTF | 43 | 8,123–8,125 | 7,506–7,508 | 4,892 | 2,965 | 1,877 | 18 | 22 | 8,469–8,471・7,836–7,838 | `mplus` |
| 063 Debian上流アーカイブ TTF | 43 | 8,545 | 7,715 | 5,291 | 2,965 | 2,258 | 36 | 22 | 8,892・8,046 | `mplus` |
| **063a TTF** | **43** | **8,559** | **7,761** | **5,297** | **2,965** | **2,264** | **36** | **22** | **8,915・8,099** | **`mplus`** |
| 063 OTF（通常） | 43 | 8,559 | 7,761 | 5,297 | 2,965 | 2,264 | 36 | 22 | 8,913・8,097 | `mplus` |
| 063 OTF（重なり除去なし） | 43 | 8,559 | 7,761 | 5,297 | 2,965 | 2,264 | 36 | 22 | 8,913・8,097 | `mplus` |
| 063 かな・漢字なし TTF | 43 | 2,190 | 1,463–1,486 | 0 | 0 | 0 | 0 | 0 | 2,213・1,468–1,491 | `mplus` |
| **063b TTF** | **43** | **8,559** | **7,761** | **5,297** | **2,965** | **2,264** | **36** | **22** | **8,915・8,099** | **`mplus`** |
| 063 M+ 1p Glyphs 原本 | 1（7マスター） | 8,585 | — | 5,297 | 2,965 | 2,264 | 36 | 22 | ソース定義8,915 | `mplus` |

旧配布の5アーカイブは実際にダウンロードし、展開した。`063-OTF` 系2種と `WITHOUT_KANA_AND_KANJI` の内部バージョンは `Version 1.063a`。OTFのグリフ数はTTFより2少ないが、同名フォントのコードポイント集合は一致する。かな・漢字なし版では `1mn` が1,486、`1m` と `2m` が1,463。各ファミリー内でウェイトによるUnicode集合の差はなかった。 全ファイルの実測値: `results/font_coverage.csv` · アーカイブとハッシュ: `results/archives.csv`

063から063aへの増分は P/C が14、M/MN が46コードポイント。いずれも削除は0。増えた漢字は `墫` `墮` `墹` `墻` `壑` `壗` の6字で、すべてJIS第2水準。063a同士で1m Regularから1p Regularに切り替えるときの差分も `1m_to_1p_regular` で確認できる。 差分の索引: `results/diff_index.csv` · 文字の追加・削除一覧: `results/diff_characters.csv`

### 063bの来歴と影響

作者の `b174f3a` が追加した `obsolete/mplus-TESTFLIGHT-063b.tar.gz` を取得した。Google Fonts の旧版ソース保管庫にある同名アーカイブも同じGit blob `87101f171312b51b601d2fef9bc9546637ffeae9`。アーカイブ内部のフォルダ名は `mplus-TESTFLIGHT-063a`。Type-1の24 TTFは2019年版とSHA256が一致し、Type-2の19 TTFの内部バージョンは `1.063`。2026年12月5日に作者が `supplements/mplus-TESTFLIGHT-063a/` として再掲載した43 TTFはすべて063bとSHA256が一致した。同梱テキスト5点は、`LICENSE_J` と `README_J` がバイト単位で一致し、`LICENSE_E`・`README_E`・`m++ipa.pe` は改行コードを正規化すると一致した。 [作者の元アーカイブ](https://raw.githubusercontent.com/coz-m/MPLUS_FONTS/b174f3a50eb60800bd033797d047887bad2b83f0/obsolete/mplus-TESTFLIGHT-063b.tar.gz) · [Google Fonts保管コピー](https://github.com/googlefonts/MPLUS_1P/blob/7caa96d1a9979bd016d24683fbce729de7c6688c/sources/obsolete/mplus-TESTFLIGHT-063b.tar.gz) · [2026年の再掲載](https://github.com/coz-m/MPLUS_FONTS/commit/43c1ea93d7de7852217f4ea9952c3ad7b87849ac)

更新されたType-2の各TTFでは、`cmap` format 14 の旧版の異体字シーケンス286件がすべて消え、`U+8FB6 U+FE00`（辶の異体字シーケンス）1件が加わった。通常のUnicode集合と字数の増減は0。既存の異体字シーケンスが必要な場合は2019年のJAIST版を選べる。 format 14 の差分: `results/diff_variation_sequences.csv`

送り幅の実測差は19書体それぞれで3コードポイント。`U+3099`（結合濁点）と `U+309A`（結合半濁点）は1,000から0、`U+FF7A`（ｺ）は1,000から500になった。作者のコミット説明にある `U+FF76`（ｶ）は、2019年のJAIST版とすべての対象書体で `hmtx` と輪郭の境界値が一致した。作者が説明で指した比較元は特定できていない。 送り幅差分CSV: `results/063b_advance_widths.csv` · [修正コミット](https://github.com/coz-m/MPLUS_FONTS/commit/b174f3a50eb60800bd033797d047887bad2b83f0)

文字集合・送り幅・format 14 のほかにも、Type-2 の19 TTFには次の差がある（063a → 063b）。
- `OS/2` の xAvgCharWidth が `2m` は500から907、`2p`・`2c` は457–540から901–921になった。Windows の GDI は日本語フォントの2バイト文字の幅にこの値を使うため、063bの `2m` をそのまま使うと字間がずれるおそれがある（GDIでの実描画は未確認）。
- GPOS から `mkmk` が消えた（`2p`・`2c`。`kern` と `mark` は残る）。`2m` の空の GPOS と、FontForge 固有の `FFTM`・`PfEd` もなくなり、`DSIG` が加わった。行の高さに関わる `hhea` / `usWin` の値は同じ。
- 輪郭データは書き直されているが、cmap にある文字の外接矩形の差は最大1単位。輪郭の面積も、`2m` Bold の `ǆ` `ǳ` `ʣ` `ʤ` で輪郭が1つ減って約15,000平方単位（6–8%）変わった以外は、差が0.4%以内に収まる。

### Glyphsソースで増える26コードポイント

`U+FE10–FE12`、`U+FE17–FE18`、`U+FE31–FE33`、`U+FE35–FE44`、`U+FE47–FE48`。この範囲には括弧、句読点などの縦書き用互換文字が含まれ、漢字の増分は0。原本では `ellipsis.vert` が2回とも `U+FE19` を持つため、fontmakeの通常変換は重複名エラーになった。検証用ビルドは原本を保持し、メモリ上で先に現れる定義を使用した。Regularマスターから輪郭と明示Unicodeを変換し、OpenTypeレイアウト機能を外したカバレッジ確認用のファイルとして出力した。検証用OTFに保持されたformat 14のシーケンスは16件。実用フォントとして使う場合には、この原本のウェイト・縦組み・レイアウトを別途ビルド検証する必要がある。 原本と取得情報: `results/candidates.csv` · [再現用スクリプト](build_probe.py)

## ライセンスを確認した範囲

JAISTのTTF・OTFアーカイブと063bはそれぞれ同梱の `LICENSE_E` / `LICENSE_J` を確認した。JAISTの4バイナリアーカイブと063bの英語版はSHA256も同一。`name` ID 13は旧許諾文で、ID 14は空欄。GlyphsのZIPには別紙ライセンスがなく、Glyphsファイル自身の `license` パラメーターに旧許諾文と2019年のM+ FONTS PROJECTの著作権表示がある。`fsType` は埋め込みフラグとして記録した。063bは作者が旧アーカイブとして追加した履歴、同梱文、フォント内部の許諾、063aと同一の文字集合を根拠に採用可能と判断した。Type-2の全輪郭について個別の制作履歴までは復元できていない。 同梱ライセンスの記録: `results/license_files.csv` · [SPDX mplus](https://spdx.org/licenses/mplus.html) · [OFL 1.1公式本文](https://openfontlicense.org/open-font-license-official-text/)

### Gitで確認できたOFLの境界

- **Google Fonts向けのOFL配布は2015年9月14日までに開始。** `rayshan/mplus-fonts` の最初のコミット `d0dcae4` に既にOFL本文と、作者の許可を受けて063以前のTESTFLIGHT 060を元にした旨がある。READMEが適用範囲を当該リポジトリに限定している。初期TTFの `name` ID 13が空欄でも、配布条件はOFL。 [初回コミット](https://github.com/rayshan/mplus-fonts/tree/d0dcae43c6c085e962bd49d7436649fb15c24cd7) · [2015年9月の配布報告](https://github.com/google/fonts/issues/62#issuecomment-140231214)
- **作者の新世代用Gitで最初に明示されたOFLは2020年5月4日19:15:39 JST。** `439cac1` がルート `OFL.txt` を追加した。直前の親 `000cf9b` と変更されたファイルは `OFL.txt` だけ。2019年12月の初回コミットはREADMEのみで、最初のGlyphsソースは明示Unicode 67字。移行前のGitにある再設計データを旧許諾と結び付ける証拠は確認できなかった。旧版配布とGoogle Fonts向けのOFL配布は並行していた。 [OFL追加コミット](https://github.com/coz-m/MPLUS_FONTS/commit/439cac1876d58a2aa1ba398f2bd05ecd0af4f6bf) · [直前のソースツリー](https://github.com/coz-m/MPLUS_FONTS/tree/000cf9b794eaa9c694f72e58926f85976f7278f0)
- **移行直前の実体を取得して計測。** `Kanji-063.glyphs` は、作者がOSDN版063aを取り込んだ `de521b2` のGit LFS実体89,488,110バイト。LFS指定のSHA256を照合した。内部許諾文は旧版と一致し、明示Unicode 5,552のうち漢字は5,297。5,552件すべてが2019年の旧Glyphs原本にも存在した。`Kanji-Extended.glyphs` の明示Unicodeは `亜` と `髙` で、双方とも063aに収録済み。再設計中の `MPLUS.glyphs` は777、当時のOTFは809、TTFは777で漢字は0。これらを合成したフォントは旧ライセンス版の候補に含めていない。 [063a由来の追加コミット](https://github.com/coz-m/MPLUS_FONTS/commit/de521b2d16399dd3646730e09a5ac8ed37d4fd03) · 実測CSV: `results/font_coverage.csv`
- OFLの参考値として、作者の `TESTFLIGHT` ブランチ先端のM PLUS 1は6,335コードポイント・漢字5,297、調査日の `master` の M PLUS 1 可変TTFは6,613・漢字5,299。新公式サイトは「5,700字以上の漢字」と説明しているが、実ファイルの漢字は5,297–5,299字で、この説明と合わない。この調査では固定したGitの実ファイルの計測値を採用した。 [TESTFLIGHTの調査リビジョン](https://github.com/coz-m/MPLUS_FONTS/tree/7973640209e70148589015a2d78c51d07a6d6004) · [masterの調査リビジョン](https://github.com/coz-m/MPLUS_FONTS/tree/43c1ea93d7de7852217f4ea9952c3ad7b87849ac) · [新公式サイト](https://mplusfonts.github.io/)

指定の3リポジトリをミラー取得した。公開されたブランチは `coz-m` が `master` / `TESTFLIGHT`、`oschrenk` が `master` / `vendor`、`rayshan` が `master`。いずれもタグは0。公開PR参照を含む到達可能コミットはそれぞれ951・4・8件。全コミットとライセンス・旧配布物に関連するパスの変更履歴を記録し、境界と候補のリビジョンでファイルを取得した。 全参照: `results/git_refs.csv` · コミット一覧: `results/git_commits.csv` · ライセンス関連ファイルの変更: `results/git_license_events.csv` · [時系列](TIMELINE.csv)

## CVS・アーカイブ・派生の調査

- 作者が2026年3月27日に追加した旧作業ツリーを、Google Fonts側の移管先でも取得した。`svg.d/kanji` の34個の `codemap` から、対応するSVGシートが現存する明示Unicode割当を集計すると、漢字集合は **063aと同じ5,297字**。これは元データの割当の計測であり、全SVGをウェイトごとにビルドした値ではない。スクリプトと旧ライセンスは同じ `obsolete` ツリー内にある。CVSの完全な履歴や各SVGの最終チェックイン日時はこの作業ツリーからは復元できない。 [作者の旧作業ツリー](https://github.com/coz-m/MPLUS_FONTS/tree/fae9f1968ef956fee8e3eceb4d5488c4177da1d3/obsolete) · [移管先](https://github.com/googlefonts/MPLUS_1P/tree/7caa96d1a9979bd016d24683fbce729de7c6688c/sources/obsolete)
- `cvs.osdn.jp` と `cvs.sourceforge.jp` の匿名CVS用TCP/2401は調査環境からタイムアウトし、旧OSDNのCVS Web画面はDNSで到達できなかった。Waybackで2019年のCVSルート画面と2023年の `svg.d` 一覧を取得。CDXの200応答は `ja.osdn.net` で4 URL、`osdn.net` で162 URL、`sourceforge.jp` で32 URLあり、確認できた範囲ではモジュール一式や新しい漢字ディレクトリ一式の取得先は見つからなかった。旧OSDN配布ページの2023年保存版に掲載された5ファイルはJAISTと一致する。 [CVSルート保存版](https://web.archive.org/web/20190612060401id_/https://ja.osdn.net/cvs/view/mplus-fonts/mplus_outline_fonts/) · [SVG一覧保存版](https://web.archive.org/web/20230301103150id_/https://ja.osdn.net/cvs/view/mplus-fonts/mplus_outline_fonts/svg.d/) · [配布ページ保存版](https://web.archive.org/web/20230301103143id_/https://ja.osdn.net/projects/mplus-fonts/releases/62344)
- メンテナーの `mplus_build` と `mplus_scripts` も全公開履歴を調査した。2021年のビルド資材はCVSからSVGを取得する作りで、現在のGitツリーに新しい字体SVGは含まれない。MigMix／Miguの2020年版は063aへの同期を明記し、Mgen+の公開履歴には古いCVS版と外部書体の合成が記録されている。合成で増えた文字は旧M+単体の収録数に加算していない。 [mplus_build](https://github.com/mandel59/mplus_build) · [mplus_scripts](https://github.com/mandel59/mplus_scripts) · [MigMix／Migu変更履歴](https://itouhiro.github.io/mixfont-mplus-ipa/changelog.html) · [Mgen+の来歴](https://github.com/tomokuni/Myrica/blob/master/SourceTTF/mgenplus-README.txt)

## 採用元ファイルの入手と再現

| 用途 | 元ファイル | SHA256 |
| --- | --- | --- |
| 最大収録数の配布TTF | [2019年063aアーカイブ](https://ftp.jaist.ac.jp/pub/osdn.net/mplus-fonts/62344/mplus-TESTFLIGHT-063a.tar.xz) | `44eb973b4b6aff574de454db105ddc23e6749c2294734bd9cb1e0d734e4cdd79` |
| 2024年の更新内容の検証 | [作者の063bアーカイブ](https://raw.githubusercontent.com/coz-m/MPLUS_FONTS/b174f3a50eb60800bd033797d047887bad2b83f0/obsolete/mplus-TESTFLIGHT-063b.tar.gz) | `48afb2d5a23eb3d3012c3058e9074dea04f3370d828ed3286663204d21ff22f0` |
| 8,585コードポイントの編集用ソース | [旧Glyphs原本のZIP](https://ftp.jaist.ac.jp/pub/osdn.net/mplus-fonts/62344/mplus-1p-063-NO_REMOVE_OVERLAP.glyphs.zip) | `362a73280c7aba3a440a277b2b9db2dcff9bd4666fd40ac2589d2f2a43308543` |

原本は `work/candidates/` に展開される。 063a 1p Regular: `work/candidates/063a-ttf/mplus-1p-regular.ttf` · 063a 1p Bold: `work/candidates/063a-ttf/mplus-1p-bold.ttf` · 063a 1m Regular: `work/candidates/063a-ttf/mplus-1m-regular.ttf` · 063a 1m Bold: `work/candidates/063a-ttf/mplus-1m-bold.ttf` · 英語ライセンス原文: `work/candidates/063a-ttf/LICENSE_E` · 日本語ライセンス原文: `work/candidates/063a-ttf/LICENSE_J` · 取得URLと個別SHA256: `results/candidates.csv`

PowerShellでリポジトリのルートから実行する。依存関係はスクリプトとロックファイルに固定し、`uv run --locked --no-project` で分離した。初回はGitのミラーとLFS実体も取得するため、配布アーカイブだけより時間と容量がかかる。すでに展開済みの環境では最初の解析を省略し、検証用OTF生成から実行できる。

```powershell
$env:UV_LINK_MODE = 'copy'
$env:PYTHONUTF8 = '1'
$env:GIT_LFS_SKIP_SMUDGE = '1'
$r = 'research/mplus-legacy'
$w = 'tmp/mplus-legacy/work'
uv run --locked --no-project "$r/analyze.py"
uv run --locked --no-project "$r/build_probe.py" `
  "$w/candidates/063-glyphs/mplus-1p-063-NO_REMOVE_OVERLAP.glyphs" `
  "$w/generated/mplus-1p-regular.otf"
uv run --locked --no-project "$r/analyze.py"
```

Unicode収録数は fontTools の `getBestCmap()` で得られた単一コードポイントの数。`.notdef` とサロゲートを除外し、補助面と私用領域は含めた。Unicodeサブテーブルの和集合との差、グリフ総数 `maxp.numGlyphs`、format 14 のシーケンスを別列で記録した。漢字は Unicode 15.1 の CJK統合漢字・互換漢字。JIS X 0213:2004 はPythonの `euc_jis_2004` で水準別に区点を変換し、分母が2,965・3,390・1,259・2,436であることを検査した。字形が規格の例示字形と同じかはこの件数では判定しない。Glyphsの実測欄は書き出し有効のグリフに明示されたUnicode、SVGの実測欄は漢字シートの割当。 [JIS X 0213対応表](https://x0213.org/codetable/index.en.html)

差分CSVでは、063aの同名ファイルを優先し、別の命名のフォントは063aの1p Regularを比較基準とした。漢字専用のソースは双方の漢字集合を比較する。`diff_index.csv` の `delta_id` で追加・削除文字を引ける。format 14は `ivs_delta_id` で引ける。Gitの参照一覧は取得時点の公開参照を記録し、フォント比較に使うリビジョンは [inputs.json](inputs.json) に固定した。非公開のCVS履歴や作者の手元に残るデータまで含めた最大値は確定できない。

## 再検証（2026年12月24日）

`analyze.py` を使わない別のスクリプトで、取得済みのファイルを計測し直した。

- **一致したもの:** 配布アーカイブ7件のSHA256、各版の収録数・漢字数・JIS水準別の字数・グリフ数、063から063aへの増分、063aと063bの同一性・送り幅・format 14 の差、Glyphs原本の8,585件と26コードポイント、`Kanji-063.glyphs` と SVG の漢字集合、時系列にある `coz-m` の主なコミットの日時・内容、`sourceFonts` の2ファイルと063aの一致。結論の変更はない。
- **直したもの:** 新公式サイトの「5,700字以上」が漢字の数であること、同梱テキストの点数、`sourceFonts` の対象ファイル名。063bのxAvgCharWidth・GPOS・輪郭の差を追記した。
- **調査後の変化:** `coz-m/MPLUS_FONTS` の `master` は2026年12月23日の `34b54ff` に進み、M PLUS 1 可変TTFは6,615コードポイント・漢字5,299になった（OFL版の参考値）。ほかの調査対象リポジトリのブランチ先端は変わっていない。 [更新コミット](https://github.com/coz-m/MPLUS_FONTS/commit/34b54fff61c86537aa4bcc176225e92d5825b00b)
- **リンク先の注意:** 旧版ファイルは `coz-m` の `master` から何度か削除されている（063aアーカイブは2024年11月28日の `53da03b`、063bと旧作業ツリーは2026年3月31日の `c0ac304`）。この報告書のリンクはコミットを固定しているため開ける。
- `sourceFonts/` には調査後に `mplus-1m-*-kanji.ttf`（M+ 1m から作った派生フォント）が加わった。`analyze.py` が原本として数えないよう、照合対象を2ファイルに限定した。
