# CLAUDE.md

Utatane は、Ubuntu Mono（欧文）、やさしさゴシックボールドV2（かな・記号）、M+ 1m（漢字・罫線）を合成したプログラミング用等幅フォント。FontForge の Python スクリプトで生成する。

## ドキュメントと作業の方針

- 1つの事柄は1か所にだけ書き、ほかからはリンクする。
- 現在の仕様とその理由だけを、経過を知らない人にも分かるように書く。変わったら追記せずに書き直し、経過は Git に任せる。
- `docs/TODO.md` には未解決の課題だけを残す。
- コードを読めば分かることは書かない。
- 作業の完了時に、実装・検証結果・文書が一致していることを確かめ、未実施の確認は明示する。

## コマンド

リポジトリ直下で実行する。Windows の FontForge は `C:\Program Files\FontForgeBuilds\bin\fontforge.exe`、Unix 系は `./fontforge/build/bin/fontforge`。

```bash
# フォント生成（dist/ に出力）
uv run fontforge -lang=py -script ./utatane.py

# 字形の検査
fontforge -lang=py -script test/test_glyphs.py

# 送り幅の検査
uv run python analysis/check_width_policy.py dist/Utatane-Regular.ttf dist/Utatane-Bold.ttf

# リントと整形
uv run ruff check
uv run ruff format
```

## 注意

- `utatane.py` は `uv run` 経由で実行する。FontForge から呼ぶ `ttx`（fontTools）を PATH に入れるため。
- `import fontforge` を含むスクリプトは `fontforge -lang=py -script` で実行する。FontForge の Python に fontTools は無い。
- `sourceFonts/`・`dist/`・`tmp/` は `.gitignore` の対象。ソースフォントの変更をコミットするときは追跡されているかを確かめる。
- 漢字とかなの作り直し（`prepare_mplus_kanji.py`、`repair_regular_kana.py`）は時間がかかる。ソースか手順を変えたときだけ実行する。

## 文書

- [README.md](README.md): 利用者向けの紹介と、ビルド手順
- [docs/フォント生成仕様.md](docs/フォント生成仕様.md): 生成処理と、その理由。`utatane.py` を変える前に読む
- [docs/文字幅仕様.md](docs/文字幅仕様.md): 送り幅の決まり
- [docs/検証手順.md](docs/検証手順.md): テストと、前の版との比較
- [docs/TODO.md](docs/TODO.md): 未解決の課題
- [docs/README.md](docs/README.md): 調査の記録を含む全体の索引
