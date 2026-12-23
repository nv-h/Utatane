"""CLI・LLM ツールの凝った表示が、Utatane の版ごとにどう見えるかを並べる HTML を作る。

見本は cli_samples.json（実際の出力、公式ソースのスナップショット、記号から組み立てた再現）。
各版のフォントを埋め込み、次の2通りの並べ方で表示する。
  - 端末: 1文字ずつセルの位置に置く（全角2セル、それ以外1セル。東アジアの幅が A の文字も1セル）
  - 文章: フォントの送り幅のまま並べる（エディター、ブラウザー、Jupyter など）
フォントに無い文字、登録だけあって輪郭が無い文字、送り幅がセルと違う文字には色を付ける。
端末側で罫線やブロック要素を自前で描く設定（Windows Terminal、VS Code の既定）は再現しない。

リポジトリ直下で、uv 経由で実行する:
    uv run python analysis/cli_display_report.py \
        --version v1.3.2=tmp/versions/Utatane_v1.3.2 --version 今回=dist
過去の版のフォントは analysis/build_version.py で作れる。
"""

import argparse
import base64
import html
import io
import json
import unicodedata
from pathlib import Path

from fontTools import subset
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

REPO = Path(__file__).resolve().parents[1]
SAMPLES = REPO / "analysis" / "cli_samples.json"
WEIGHTS = {"Regular": 400, "Bold": 700}
RANGES = (
    ("罫線素片", 0x2500, 0x257F),
    ("ブロック要素", 0x2580, 0x259F),
    ("幾何学模様", 0x25A0, 0x25FF),
    ("その他の記号", 0x2600, 0x26FF),
    ("装飾記号", 0x2700, 0x27BF),
    ("技術用記号", 0x2300, 0x23FF),
    ("点字", 0x2800, 0x28FF),
)
MISSING, EMPTY, WRONG_WIDTH = "m", "e", "w"


def cells(character):
    """端末が割り当てるセル数"""
    if unicodedata.category(character) in {"Mn", "Me", "Cf"}:
        return 0
    return 2 if unicodedata.east_asian_width(character) in {"W", "F"} else 1


class Font:
    def __init__(self, path):
        self.path = path
        self.font = TTFont(path)
        self.cmap = self.font.getBestCmap()
        self.glyphs = self.font.getGlyphSet()
        self.half = self.font["hmtx"][self.cmap[ord("A")]][0]

    def bounds(self, character):
        pen = BoundsPen(self.glyphs)
        self.glyphs[self.cmap[ord(character)]].draw(pen)
        return pen.bounds

    def problem(self, character):
        if ord(character) not in self.cmap:
            return MISSING
        # 空白と、点が1つも無い点字（U+2800）は、中身が無いのが正しい
        blank = unicodedata.category(character)[0] == "Z" or character == "\u2800"
        if not blank and self.bounds(character) is None:
            return EMPTY
        advance = self.font["hmtx"][self.cmap[ord(character)]][0]
        # 送り幅がセルと1割以上違うもの（v1.0.6 の端数などは見ない）
        if abs(advance - cells(character) * self.half) > self.half * 0.1:
            return WRONG_WIDTH
        return ""

    def woff(self, text):
        font = TTFont(self.path)
        options = subset.Options()
        options.name_IDs = []
        options.layout_features = []
        subsetter = subset.Subsetter(options)
        subsetter.populate(text=text)
        subsetter.subset(font)
        font.flavor = "woff"
        buffer = io.BytesIO()
        font.save(buffer)
        return base64.b64encode(buffer.getvalue()).decode("ascii")

    def vertical_gap(self):
        """│ を行間なしで重ねたときの、すき間（正）と、はみ出し（上下）"""
        hhea = self.font["hhea"]
        _, bottom, _, top = self.bounds("│")
        line = hhea.ascent - hhea.descent + hhea.lineGap
        return {
            "line": f"{hhea.ascent} / {hhea.descent}",
            "gap": max(0, round(line - (top - bottom))),
            "over": max(0, round(top - hhea.ascent))
            + max(0, round(hhea.descent - bottom)),
            "em": self.font["head"].unitsPerEm,
        }


def render_text(text, problems):
    """1文字ずつ span にする（端末表示でセルに合わせるため）。続く ASCII はまとめる"""
    lines = []
    for line in text.split("\n"):
        parts, plain = [], ""
        for character in line:
            if " " <= character <= "~":
                plain += character
                continue
            if plain:
                parts.append(html.escape(plain))
                plain = ""
            classes = f"c{cells(character)} {problems[character]}".strip()
            parts.append(f'<i class="{classes}">{html.escape(character)}</i>')
        parts.append(html.escape(plain))
        lines.append(f"<div>{''.join(parts) or ' '}</div>")
    return "".join(lines)


def symbols_of(samples):
    return sorted(
        {
            c
            for s in samples
            for c in s["text"]
            if ord(c) > 0x7E
            and unicodedata.category(c)[0] in "SP"
            and cells(c) == 1  # 絵文字は対象外
        }
    )


def character_list(characters):
    return "".join(
        f'<span title="U+{ord(c):04X} {html.escape(unicodedata.name(c, ""))}">'
        f"{html.escape(c)}</span>"
        for c in characters
    )


def summary_tables(fonts, samples):
    symbols = symbols_of(samples)
    labels = list(fonts)
    head = "".join(f"<th>{html.escape(label)}</th>" for label in labels)
    rows = []

    def row(title, values, best=None):
        cells_html = "".join(
            f'<td class="{"good" if v == best else ""}">{v}</td>' for v in values
        )
        rows.append(f'<tr><th scope="row">{title}</th>{cells_html}</tr>')

    kinds = {
        label: {c: fonts[label]["Regular"].problem(c) for c in symbols}
        for label in labels
    }
    for key, title in (
        (MISSING, "フォントに無い"),
        (EMPTY, "登録だけで中身が空"),
        (WRONG_WIDTH, "送り幅がセルと違う"),
        ("", "問題なし"),
    ):
        row(
            f"{title}（見本の記号 {len(symbols)} 字中）",
            [sum(v == key for v in kinds[label].values()) for label in labels],
        )
    gaps = [fonts[label]["Regular"].vertical_gap() for label in labels]
    row("行の高さ（ascent / descent）", [g["line"] for g in gaps])
    row("│ を重ねたときのすき間", [g["gap"] for g in gaps], 0)
    row("│ が行からはみ出す量", [g["over"] for g in gaps], 0)
    for name, first, last in RANGES:
        values = []
        for label in labels:
            font = fonts[label]["Regular"]
            values.append(
                sum(
                    font.problem(chr(cp)) not in (MISSING, EMPTY)
                    for cp in range(first, last + 1)
                    if unicodedata.name(chr(cp), "")
                )
            )
        total = sum(
            bool(unicodedata.name(chr(cp), "")) for cp in range(first, last + 1)
        )
        row(f"{name}（全 {total} 字のうち描ける字）", values, total)
    table = f'<div class="scroll"><table><tr><th></th>{head}</tr>{"".join(rows)}</table></div>'

    lists = []
    for label in labels:
        blocks = []
        for key, title in (
            (MISSING, "無い"),
            (EMPTY, "空"),
            (WRONG_WIDTH, "幅が違う"),
        ):
            found = [c for c in symbols if kinds[label][c] == key]
            if found:
                blocks.append(
                    f'<p><b class="{key}">{title} {len(found)}</b> '
                    f'<span class="chars">{character_list(found)}</span></p>'
                )
        lists.append(f"<h3>{html.escape(label)}</h3>{''.join(blocks)}")
    return table, "".join(lists)


CSS = """
:root{--bg:#fff;--fg:#1c2024;--sub:#5b636b;--line:#d5dade;--term:#10151a;--tfg:#dfe5ea;
--miss:#c2313b;--empty:#8a4fd0;--width:#b87500;--good:#dff2e3}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.7 "Yu Gothic UI","Noto Sans JP",sans-serif}
header,section{max-width:1800px;margin:auto;padding:16px 24px}
h1{font-size:24px;margin:8px 0}h2{font-size:20px;margin:24px 0 8px}h3{font-size:16px;margin:20px 0 4px}
p{margin:4px 0 8px;max-width:75em}.sub{color:var(--sub);font-size:13px}
nav{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line);padding:8px 24px;
display:flex;flex-wrap:wrap;gap:6px 22px;align-items:center}
nav fieldset{border:0;padding:0;margin:0;display:flex;gap:10px;flex-wrap:wrap}
nav label{white-space:nowrap}
.scroll{overflow-x:auto}table{border-collapse:collapse}
th,td{border:1px solid var(--line);padding:4px 10px;text-align:right;white-space:nowrap}
th{text-align:left;font-weight:600}td.good{background:var(--good)}
.row{display:flex;flex-wrap:wrap;gap:12px}
figure{margin:0;max-width:100%;overflow-x:auto}figure[hidden]{display:none}figcaption{font-weight:600;font-size:13px}
.t{background:var(--term);color:var(--tfg);padding:10px 14px;font-size:var(--size);line-height:var(--lh);
font-weight:var(--weight)}
.t div{white-space:pre;height:calc(var(--lh)*1em)}
.t i{font-style:normal}
.grid .t i{display:inline-block;height:calc(var(--lh)*1em);vertical-align:top;white-space:pre;overflow:visible}
.grid .c0{width:0}.grid .c1{width:.5em}.grid .c2{width:1em}
.mark .t .m{background:var(--miss)}.mark .t .e{background:var(--empty)}
.mark .t .w{box-shadow:inset 0 -2px var(--width)}
b.m{color:var(--miss)}b.e{color:var(--empty)}b.w{color:var(--width)}
.chars span{display:inline-block;font:17px/1.6 "Segoe UI Symbol",sans-serif;padding:0 3px}
"""

SCRIPT = """
const $=s=>document.querySelectorAll(s),root=document.documentElement,main=document.getElementById('samples');
function apply(){
 for(const b of $('[name=v]'))for(const f of $('figure[data-v="'+b.value+'"]'))f.hidden=!b.checked;
 main.classList.toggle('grid',document.querySelector('[name=mode]:checked').value=='grid');
 main.classList.toggle('mark',document.getElementById('mark').checked);
 root.style.setProperty('--size',document.getElementById('size').value+'px');
 root.style.setProperty('--lh',document.getElementById('lh').value);
 root.style.setProperty('--weight',document.getElementById('bold').checked?700:400);
}
document.querySelector('nav').addEventListener('input',apply);apply();
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--version", action="append", required=True, help="ラベル=フォントのある場所"
    )
    parser.add_argument(
        "--hide", action="append", default=[], help="最初は隠しておく版のラベル"
    )
    parser.add_argument(
        "--output", type=Path, default=REPO / "tmp" / "cli-display" / "cli_display.html"
    )
    args = parser.parse_args()
    samples = json.loads(SAMPLES.read_text(encoding="utf-8"))
    text = "".join(sorted(set("".join(s["text"] for s in samples)))).replace("\n", "")

    fonts, faces = {}, []
    for index, value in enumerate(args.version):
        label, directory = value.split("=", 1)
        fonts[label] = {}
        for weight, css_weight in WEIGHTS.items():
            font = Font(Path(directory) / f"Utatane-{weight}.ttf")
            fonts[label][weight] = font
            faces.append(
                f"@font-face{{font-family:U{index};font-weight:{css_weight};"
                f"src:url(data:font/woff;base64,{font.woff(text)})}}"
            )
    faces += [
        f".v{i} .t{{font-family:U{i},'Segoe UI Emoji','Segoe UI Symbol',monospace}}"
        for i in range(len(fonts))
    ]
    problems = {
        label: {c: weights["Regular"].problem(c) for c in text}
        for label, weights in fonts.items()
    }

    body, group = [], None
    for sample in samples:
        if sample["group"] != group:
            group = sample["group"]
            body.append(f"<h2>{html.escape(group)}</h2>")
        figures = "".join(
            f'<figure class="v{i}" data-v="{i}"><figcaption>{html.escape(label)}</figcaption>'
            f'<div class="t">{render_text(sample["text"], problems[label])}</div></figure>'
            for i, label in enumerate(fonts)
        )
        body.append(
            f'<h3 id="{sample["id"]}">{html.escape(sample["title"])}</h3>'
            f'<p class="sub">{html.escape(sample["kind"])}: {html.escape(sample["source"])}</p>'
            f'<div class="row">{figures}</div>'
        )
    table, lists = summary_tables(fonts, samples)
    boxes = "".join(
        f'<label><input type="checkbox" name="v" value="{i}"'
        f"{'' if label in args.hide else ' checked'}> {html.escape(label)}</label>"
        for i, label in enumerate(fonts)
    )
    page = f"""<!DOCTYPE html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>CLI 表示の版ごとの比較</title>
<style>{"".join(faces)}{CSS}</style>
<header><h1>CLI 表示の版ごとの比較</h1>
<p>「端末」は1文字ずつセルに置いた並び、「文章」はフォントの送り幅のままの並び（エディターやブラウザー、Jupyter）です。
<b class="m">赤い地</b>はフォントに無く別のフォントで補った字、<b class="e">紫の地</b>は登録だけあって中身が空の字、
<b class="w">橙の下線</b>は送り幅がセルと違う字です。</p>
<p class="sub">Windows Terminal と VS Code の端末は、既定では罫線・ブロック要素を自前で描くので、この範囲はフォントの違いが出ません。</p></header>
<nav><fieldset>{boxes}</fieldset>
<fieldset><label><input type="radio" name="mode" value="grid" checked> 端末</label>
<label><input type="radio" name="mode" value="flow"> 文章</label></fieldset>
<label>大きさ <input id="size" type="number" min="8" max="48" value="16"></label>
<label>行の高さ <input id="lh" type="number" min="1" max="2" step="0.05" value="1"></label>
<label><input id="bold" type="checkbox"> 太字</label>
<label><input id="mark" type="checkbox" checked> 色を付ける</label></nav>
<section><h2>集計（Regular）</h2>{table}</section>
<section id="samples" class="grid mark">{"".join(body)}</section>
<section><h2>問題のある記号</h2>{lists}</section>
<script>{SCRIPT}</script></html>"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(page, encoding="utf-8")
    print(f"HTML: {args.output}（{len(page) / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
