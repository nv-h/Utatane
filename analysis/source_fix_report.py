"""和文のソースの変更（-30 のかな系の修正と、漢字の M+ への置き換え）を前後で比べる HTML を作る。

1. YasashisaGothicBold-V2_-30.ttf の修正: git の参照（既定は直近のリリースのタグ）の -30 と、作業ツリーの -30 で
   輪郭が変わったグリフを、修正前・修正後・V2（細くする前の Bold。かな系の手本）で並べる
2. 漢字の置き換え（utatane.py の MPLUS_KANJI）: Regular は -30 と M+ 1m Regular から作った漢字
   （prepare_mplus_kanji.py）、Bold は V2 と M+ 1m Bold から作った漢字を比べ、元の M+ も並べる。
   形の違いが大きい字と、無作為に選んだ字を出す

座標はどれもソースフォントのもの（Utatane に入れる前）。

リポジトリ直下で、uv 経由で実行する:
    uv run python analysis/source_fix_report.py
    uv run python analysis/source_fix_report.py --before-ref HEAD  # コミット前の変更だけを見る
"""

import argparse
import html
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from outline_morph import grid_mask, polygons
from repair_regular_kana import KANA_RANGES, kana_family

SOURCE = REPO / "sourceFonts"
REGULAR = "YasashisaGothicBold-V2_-30.ttf"
BOLD = "YasashisaGothicBold-V2.ttf"
MPLUS = {"Regular": "mplus-1m-regular.ttf", "Bold": "mplus-1m-bold.ttf"}
KANJI = {"Regular": "mplus-1m-regular-kanji.ttf", "Bold": "mplus-1m-bold-kanji.ttf"}
KANJI_RANGES = (
    (0x4E00, 0x9FCF),
    (0x3400, 0x4DBF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2A6DF),
)
GRID = 4
COLS = np.arange(-120, 1120, GRID) + 0.37
ROWS = np.arange(-300, 960, GRID) + 0.61
CSS = """
body{font:15px/1.55 system-ui,sans-serif;color:#192b30;background:#f6f8f7;width:min(1600px,calc(100% - 32px));margin:20px auto}
h2{margin-top:2em;border-bottom:2px solid #c9d6d3}h3{margin-top:1.5em}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(560px,1fr));gap:8px}
.card{background:white;border:1px solid #d8e1df;border-radius:6px;padding:6px 8px}
.figs{display:flex;gap:6px}figure{margin:0;text-align:center}figcaption,small{font-size:12px;color:#52666b}
.ch{font-size:18px;font-weight:600}svg{display:block;overflow:visible}
.box{fill:#eef4f2;stroke:#8aa39d;stroke-width:4}.ink{fill:#16322e}.same{fill:#b9c6c3}
.red{fill:#d03b3b}.blue{fill:#2a6fd6}
table{border-collapse:collapse;background:white}td,th{border:1px solid #d8e1df;padding:3px 10px;text-align:right}
"""


def latest_release():
    """HEAD から辿れる直近のリリースのタグ（フォーク元の Cica のタグは除く）"""
    result = subprocess.run(
        ["git", "describe", "--tags", "--abbrev=0", "--match", "Utatane_v*"],
        cwd=REPO,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        sys.exit(
            "リリースのタグが無い（git fetch --tags で取るか、--before-ref で指定する）"
        )
    return result.stdout.strip()


def git_font(ref, name, work):
    """git の参照にあるソースフォントを取り出す"""
    data = subprocess.run(
        ["git", "show", f"{ref}:sourceFonts/{name}"],
        cwd=REPO,
        check=True,
        capture_output=True,
    ).stdout
    path = work / f"{ref.replace('/', '_')}-{name}"
    path.write_bytes(data)
    return TTFont(path)


def svg_path(glyph_set, name):
    pen = SVGPathPen(glyph_set)
    glyph_set[name].draw(pen)
    return pen.getCommands()


def raster(glyph_set, name):
    return grid_mask(polygons(glyph_set, name), COLS, ROWS).ravel()


class Cards:
    """前・後・参考・重ね を並べるカード"""

    def __init__(self):
        self.count = 0

    def card(self, label, note, adv, panels, before, after):
        """panels: [(見出し, path)]、重ねは before / after の path から作る"""
        self.count += 1
        i = self.count
        box = f'viewBox="-60 -900 {adv + 120} 1160" width="150" height="{1160 * 150 / (adv + 120):.0f}"'
        frame = f'<rect x="0" y="-880" width="{adv}" height="1000" class="box"/>'

        def path(d, cls="", extra=""):
            return f'<path d="{d}" class="{cls}" transform="scale(1,-1)" {extra}/>'

        def mask(mid, d):
            return (
                f'<mask id="{mid}"><rect x="-300" y="-1300" width="1800" height="1800" fill="white"/>'
                f"{path(d, extra='fill=' + chr(34) + 'black' + chr(34))}</mask>"
            )

        over = (
            f"<defs>{mask(f'a{i}', after)}{mask(f'b{i}', before)}</defs>{frame}"
            f"{path(after, 'same')}{path(before, 'same')}"
            f'<g mask="url(#a{i})">{path(before, "red")}</g>'
            f'<g mask="url(#b{i})">{path(after, "blue")}</g>'
        )
        figs = "".join(
            f"<figure><svg {box}>{frame}{path(d, 'ink')}</svg><figcaption>{html.escape(title)}</figcaption></figure>"
            for title, d in panels
        )
        return (
            f'<div class="card"><div class="figs">{figs}'
            f"<figure><svg {box}>{over}</svg><figcaption>重ね</figcaption></figure></div>"
            f'<div class="meta"><span class="ch">{html.escape(label)}</span> <small>{html.escape(note)}</small></div></div>'
        )


def label_of(name, reverse):
    cp = reverse.get(name)
    return f"{chr(cp)} U+{cp:04X}" if cp else name


def kana_section(cards, before, after, bold, ref):
    """-30 で輪郭が変わったグリフ"""
    reverse = {}
    for cp, name in after.getBestCmap().items():
        reverse.setdefault(name, cp)
    bg, ag, vg = before.getGlyphSet(), after.getGlyphSet(), bold.getGlyphSet()
    kana = kana_family(after)
    changed = []
    for name in after.getGlyphOrder():
        a, b = before["glyf"][name], after["glyf"][name]
        if a.getCoordinates(before["glyf"])[0] == b.getCoordinates(after["glyf"])[0]:
            continue
        old, new = raster(bg, name), raster(ag, name)
        changed.append(
            (int((old & ~new).sum() + (new & ~old).sum()) * GRID * GRID, name)
        )
    changed.sort(reverse=True)
    body = "".join(
        cards.card(
            label_of(name, reverse),
            f"差の面積 {area}" + ("" if name in kana else "（かな系以外）"),
            after["hmtx"][name][0],
            [
                (f"修正前（{ref}）", svg_path(bg, name)),
                ("修正後", svg_path(ag, name)),
                ("V2（手本）", svg_path(vg, name)),
            ],
            svg_path(bg, name),
            svg_path(ag, name),
        )
        for area, name in changed
    )
    return f"""<h2>1. YasashisaGothicBold-V2_-30 の修正（{len(changed)} 字）</h2>
<p>修正前（{html.escape(ref)} の -30）と、作業ツリーの -30 で輪郭が変わったグリフ（差の大きい順）。
かな系は repair_regular_kana.py で、V2 の字の縁からちょうど15単位内側を輪郭にした形（削り直し）に置き換えた。
V2 は細くする前の Bold で、修正後の形はこれを一様に細くしたものになっているはず。</p>
<p>「重ね」: <span style="color:#d03b3b">赤</span> = 修正で無くなった部分（トンガリ・膨らみ）、
<span style="color:#2a6fd6">青</span> = 修正で加わった部分（欠けていた画・継ぎ目の欠け）。</p>
<div class="cards">{body}</div>"""


def kanji_section(cards, weight, yasashisa, kanji, mplus, label, top, sample):
    """漢字の置き換え（1つの太さ）。kanji = M+ から作った漢字、mplus = 元の M+"""
    reverse = {}
    for cp, name in yasashisa.getBestCmap().items():
        reverse.setdefault(name, cp)
    ycmap, mcmap, ocmap = (
        yasashisa.getBestCmap(),
        kanji.getBestCmap(),
        mplus.getBestCmap(),
    )
    yg, mg, og = yasashisa.getGlyphSet(), kanji.getGlyphSet(), mplus.getGlyphSet()
    cps = [
        cp
        for cp in sorted(ycmap)
        if any(lo <= cp <= hi for lo, hi in KANJI_RANGES) and cp in mcmap
    ]
    missing = [
        cp
        for cp in sorted(ycmap)
        if any(lo <= cp <= hi for lo, hi in KANJI_RANGES) and cp not in mcmap
    ]
    rows = []
    for cp in cps:
        a, b = raster(yg, ycmap[cp]), raster(mg, mcmap[cp])
        union = (a | b).sum()
        rows.append((float((a & b).sum() / union) if union else 1.0, cp))
    rows.sort()
    iou = np.array([r[0] for r in rows])
    random.seed(1)
    rest = rows[top:]
    picked = random.sample(rest, min(sample, len(rest)))

    def card(r):
        score, cp = r
        y, m = ycmap[cp], mcmap[cp]
        return cards.card(
            f"{chr(cp)} U+{cp:04X}",
            f"重なり {score:.3f}",
            yasashisa["hmtx"][y][0],
            [
                (f"今（{label}）", svg_path(yg, y)),
                ("置き換え後", svg_path(mg, m)),
                (f"元の M+ 1m {weight}", svg_path(og, ocmap[cp])),
            ],
            svg_path(yg, y),
            svg_path(mg, m),
        )

    table = "".join(
        f"<tr><td>{p}%</td><td>{v:.3f}</td></tr>"
        for p, v in zip((1, 5, 25, 50, 75), np.percentile(iou, (1, 5, 25, 50, 75)))
    )
    return f"""<h3>{weight}: {label} → M+ 1m {weight} から作った漢字（{len(cps)} 字）</h3>
<p>重なり = 共通部分 ÷ どちらかにある部分（{GRID} 単位の格子で数えた）。
置き換え後に無いため、やさしさゴシックのまま残る漢字: {len(missing)} 字 {html.escape("".join(map(chr, missing[:50])))}</p>
<table><tr><th>下から</th><th>重なり</th></tr>{table}</table>
<p>「重ね」: <span style="color:#d03b3b">赤</span> = 今にだけある部分、<span style="color:#2a6fd6">青</span> = 置き換え後にだけある部分。</p>
<h4>重なりの小さい {top} 字</h4><div class="cards">{"".join(card(r) for r in rows[:top])}</div>
<h4>無作為に選んだ {len(picked)} 字</h4><div class="cards">{"".join(card(r) for r in picked)}</div>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--before-ref",
        help="修正前の -30 を取り出す git の参照（既定は直近のリリースのタグ）",
    )
    parser.add_argument("--top", type=int, default=60, help="重なりの小さい字の数")
    parser.add_argument("--sample", type=int, default=40, help="無作為に選ぶ字の数")
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO / "tmp" / "source-fix" / "source_fix.html",
    )
    args = parser.parse_args()
    before_ref = args.before_ref or latest_release()
    print(f"修正前: {before_ref}", flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)

    before = git_font(before_ref, REGULAR, args.output.parent)
    after = TTFont(SOURCE / REGULAR)
    bold = TTFont(SOURCE / BOLD)
    cards = Cards()
    parts = [kana_section(cards, before, after, bold, before_ref)]
    parts.append(
        "<h2>2. 漢字の置き換え（M+ 1m から作った漢字）</h2>"
        "<p>やさしさゴシックボールドV2 の漢字は、M+ の Bold を em の中心付近を基準に約0.976倍し、"
        "外側の角を半径約10で丸めたもの。utatane.py は、やさしさゴシックにある漢字を、"
        "M+ 1m から同じように作った漢字（prepare_mplus_kanji.py）に置き換える。"
        "Bold は M+ 1m Bold を縮めて角を半径10で丸めたもの（V2 とほぼ同じ）。"
        "Regular は M+ 1m Regular を縮め、今の -30 と同じ太さになるよう縁を3単位太らせ、角を半径8で丸めたもの。</p>"
    )
    for weight, yasashisa, label in (
        ("Regular", after, "-30"),
        ("Bold", bold, "V2"),
    ):
        parts.append(
            kanji_section(
                cards,
                weight,
                yasashisa,
                TTFont(SOURCE / KANJI[weight]),
                TTFont(SOURCE / MPLUS[weight]),
                label,
                args.top,
                args.sample,
            )
        )
        print(f"{weight}: done", flush=True)
    kana_note = "・".join(f"U+{lo:04X}〜U+{hi:04X}" for lo, hi in KANA_RANGES)
    page = f"""<!doctype html><html lang="ja"><meta charset="utf-8"><title>和文ソースの変更の前後比較</title>
<style>{CSS}</style>
<h1>和文ソースの変更の前後比較</h1>
<p>かな系 = {kana_note} と、GSUB の置換でそこから届くグリフ。灰色の箱は送り幅と em（-120〜880）。</p>
{"".join(parts)}</html>"""
    args.output.write_text(page, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
