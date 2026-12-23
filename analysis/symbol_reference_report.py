"""記号の収録・送り幅・字形を、参考にするフォントと並べて見る HTML を作る。

1行に1文字、1列に1フォント。各フォントの半角幅が同じ大きさになるように揃え、セルの枠
（薄い線。2本目は全角の右端）の上に字形を描く。フォントに無い字は「—」。
CSS のフォントではなく輪郭を直接描くので、別のフォントで補われることはない。

例（リポジトリ直下で、uv 経由で実行する。.zip の中のフォントは「zip のパス!ファイル名」）:
    uv run python analysis/symbol_reference_report.py \
        --font Utatane=dist/Utatane-Regular.ttf \
        --font "Cica=tmp/width-reference-fonts/Cica_v5.0.3.zip!Cica-Regular.ttf"
"""

import argparse
import html
import io
import unicodedata
import zipfile
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

REPO = Path(__file__).resolve().parents[1]
GROUPS = {
    "罫線素片（Utatane に無い23字と、比べるための ─ │ ┼）": "─│┼╌╍╎╏╭╮╯╰╱╲╳╴╵╶╷╸╹╺╻╼╽╾╿",
    "点字（代表）": "⠁⠋⠙⠿⡇⢸⣀⣤⣶⣿",
    "LLM の CLI・スピナーの記号（Utatane に無い字）": "❯❱⎿⏺⏵⏸✢✳✶✻✽✱✦✧⊶⊷⚠⚙▣◐◑◒◓◔◕◉◈◍◜◝◞◟◠◡◢◣◤◥"
    "◧◨◰◱◲◳◴◵◶◷▰▱▧▨▩▹↺↻⟳↪↦⌃⌄⌕⎇⦿",
    "幅を見直す字": "✓✔✕✖✗✘☐☑☒↵⋮⋯⌘⌥⇥⇧►◄▶◀←→↑↓⇒⇔■□▲△▼▽◆◇●○◎★☆※①Ⅰ",
}


def open_font(value):
    if "!" in value:
        archive, name = value.split("!", 1)
        with zipfile.ZipFile(archive) as z:
            member = next(n for n in z.namelist() if n.split("/")[-1] == name)
            return TTFont(io.BytesIO(z.read(member)))
    return TTFont(value, fontNumber=0)


class Column:
    def __init__(self, value):
        label, path = value.split("=", 1)
        self.label = label
        font = open_font(path)
        self.cmap = font.getBestCmap()
        self.glyphs = font.getGlyphSet()
        self.metrics = font["hmtx"]
        # A が無い記号専用のフォントは em の半分を半角とみなす
        self.half = (
            self.metrics[self.cmap[ord("A")]][0]
            if ord("A") in self.cmap
            else font["head"].unitsPerEm / 2
        )

    def cell(self, character):
        name = self.cmap.get(ord(character))
        if name is None:
            return '<td class="none">—</td>'
        scale = 500 / self.half
        pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.0f}")
        self.glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, 0, 0)))
        width = self.metrics[name][0] / self.half
        kind = "wide" if width >= 1.5 else ""
        return (
            f'<td class="{kind}"><svg viewBox="-150 -950 1300 1300">'
            '<path class="grid" d="M0-800H1000V200H0ZM500-800V200"/>'
            f'<path d="{pen.getCommands()}"/></svg><small>{width:.3g}</small></td>'
        )


CSS = """
body{margin:0;padding:16px 24px;font:14px/1.6 "Yu Gothic UI",sans-serif;color:#1c2024;background:#fff}
h1{font-size:22px}h2{font-size:18px;margin-top:28px}
table{border-collapse:collapse}th,td{border:1px solid #d5dade;padding:2px 6px;text-align:center}
thead th{position:sticky;top:0;background:#f3f5f7;font-size:12px}
tbody th{text-align:left;font-weight:400;font-size:12px;white-space:nowrap}
svg{width:64px;height:64px;display:block}.grid{fill:none;stroke:#9ec3e6;stroke-width:10}
small{color:#5b636b}.wide{background:#fff4dc}.none{color:#a0a7ad}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--font", action="append", required=True, help="ラベル=フォントのパス"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO / "tmp" / "cli-display" / "symbol_reference.html",
    )
    args = parser.parse_args()
    columns = [Column(value) for value in args.font]
    head = "".join(f"<th>{html.escape(c.label)}</th>" for c in columns)
    body = []
    for title, characters in GROUPS.items():
        rows = "".join(
            f"<tr><th>U+{ord(c):04X} {unicodedata.east_asian_width(c)}<br>"
            f"{html.escape(unicodedata.name(c).lower())}</th>"
            f"{''.join(column.cell(c) for column in columns)}</tr>"
            for c in characters
        )
        body.append(
            f"<h2>{html.escape(title)}</h2><table><thead><tr><th></th>{head}</tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )
    page = (
        '<!DOCTYPE html><html lang="ja"><meta charset="utf-8"><title>記号の字形と幅の比較</title>'
        f"<style>{CSS}</style><h1>記号の字形と幅の比較</h1>"
        "<p>枠の左半分が半角1セル。数字は送り幅（半角 = 1）で、1.5 以上は黄色。"
        "行の見出しの N / A は東アジアの幅。</p>" + "".join(body)
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(page, encoding="utf-8")
    print(f"HTML: {args.output}（{len(page) / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
