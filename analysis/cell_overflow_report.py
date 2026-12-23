"""セル（送り幅の範囲）からはみ出すグリフと、字面全体の範囲（head の xMin / xMax）を一覧する HTML を作る。

- 字面全体の範囲: Windows の GDI は tmMaxCharWidth を head の xMax − xMin から作る。
  どのグリフがその範囲を広げているかを示す。
- 幅調整の計算の誤り: utatane.py の improved_width_adjustment() は、左右の余白の片方が負で
  合計が正のとき、余白の配分比が 0〜1 の外に出て、グリフをセルの遠くへ動かしてしまう。
  その影響を受けたグリフ（元のやさしさゴシックとの比較つき）。
- セルからはみ出す入力可能な文字: 原因（上の誤り / やさしさゴシックの字形が幅より広い /
  Ubuntu Mono の字形）ごとに分ける。

リポジトリ直下で実行する:
    uv run python analysis/cell_overflow_report.py
出力は tmp/cell-overflow/cell_overflow.html。Windows では GDI の TEXTMETRIC も実測する。
"""

import ctypes
import html
import sys
import unicodedata
from collections import Counter, defaultdict

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from visualize_win_clipping import DIST, WEIGHTS, glyph_bounds, rename
from win_clipping_report import gsub_outputs, webfont

REPO = DIST.parent
OUT = REPO / "tmp" / "cell-overflow"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from width_policy import expected_cells

SOURCES = {
    "Regular": "YasashisaGothicBold-V2_-30.ttf",
    "Bold": "YasashisaGothicBold-V2.ttf",
}
JP_SCALE = 800 / 880  # utatane.py の JP_A_RAT（LATIN_ASCENT / JP_ASCENT）
TOLERANCE = 3  # 誤りの式で予測した位置と実際の位置の差の許容（座標の丸め）
CSS_WEIGHT = {"Regular": 400, "Bold": 700}
VIEW_TOP, VIEW_BOTTOM = 1000, 350
PX_PER_UNIT = 0.085
SAMPLES = ("a≦b≧c", "≦≦≧≧", "x≤y≦z", "∛8=2", "⋀⋁", "磬聲馨")


# ---------------------------------------------------------------- 集計


def mplus_cells():
    font = TTFont(REPO / "sourceFonts" / "mplus-1m-regular.ttf")
    half = font["head"].unitsPerEm // 2
    metrics = font["hmtx"].metrics
    return {
        cp: metrics[g][0] // half
        for cp, g in font.getBestCmap().items()
        if metrics[g][0] in (half, 2 * half)
    }


def substitution_inputs(font):
    """置換で作られるグリフ → (機能タグ, 元の文字) の集合（文脈なしの単純な置換だけ）"""
    table = font["GSUB"].table
    lookups = table.LookupList.Lookup
    cmap = {g: cp for cp, g in font.getBestCmap().items()}
    found = defaultdict(set)
    for record in table.FeatureList.FeatureRecord:
        for index in record.Feature.LookupListIndex:
            for st in lookups[index].SubTable:
                st = getattr(st, "ExtSubTable", st)
                pairs = []
                if hasattr(st, "mapping"):
                    pairs = [
                        (i, o) for i, o in st.mapping.items() if isinstance(o, str)
                    ]
                elif hasattr(st, "alternates"):
                    pairs = [(i, o) for i, os in st.alternates.items() for o in os]
                for source, glyph in pairs:
                    if source in cmap:
                        found[glyph].add((record.FeatureTag, chr(cmap[source])))
    return found


def buggy_left(lsb, rsb, width, target):
    """improved_width_adjustment() と同じ式で、幅を target にしたあとの左の余白"""
    total = lsb + rsb
    ratio = lsb / total if total > 0 else 0.5
    return int((total + target - width) * ratio), ratio


def collect(weight, cells):
    font = TTFont(DIST / f"Utatane-{weight}.ttf")
    source = TTFont(REPO / "sourceFonts" / SOURCES[weight])
    bounds, source_bounds = glyph_bounds(font), glyph_bounds(source)
    hmtx, source_hmtx = font["hmtx"], source["hmtx"]
    codepoints = defaultdict(list)
    for cp, name in font.getBestCmap().items():
        codepoints[name].append(cp)
    produced = gsub_outputs(font)
    inputs = substitution_inputs(font)

    glyphs = {}
    for name, (x_min, _, x_max, _) in bounds.items():
        advance = hmtx[name][0]
        info = {
            "name": name,
            "advance": advance,
            "x_min": round(x_min),
            "x_max": round(x_max),
            "over": max(-x_min, x_max - advance) if advance else 0,
            "codepoints": sorted(codepoints.get(name, [])),
            "features": sorted(produced.get(name, ())),
            "inputs": sorted(inputs.get(name, ())),
            "origin": "jp" if name.startswith("Identity.") else "latin",
            "bug": None,
        }
        if info["origin"] == "jp" and name in source_bounds and advance:
            s_min, _, s_max, _ = source_bounds[name]
            s_adv = source_hmtx[name][0]
            lsb, rsb = s_min * JP_SCALE, (s_adv - s_max) * JP_SCALE
            if lsb + rsb > 0 and (lsb < 0 or rsb < 0):
                predicted, ratio = buggy_left(lsb, rsb, s_adv * JP_SCALE, advance)
                # 誤りが無ければ、余白の増減を左右に半分ずつ配った位置になる
                expected = lsb + (advance - s_adv * JP_SCALE) / 2
                # 比率が合計ほぼ 0 の割り算なので、FontForge の丸めで予測が数%ずれる
                error = abs(predicted - x_min)
                if error <= TOLERANCE + 0.2 * abs(predicted - expected):
                    info["bug"] = {
                        "lsb": lsb,
                        "rsb": rsb,
                        "ratio": ratio,
                        "predicted": predicted,
                        "width": s_adv * JP_SCALE,
                        "source": (s_min, s_max, s_adv),
                    }
        if info["codepoints"]:
            info["cells"] = {expected_cells(cp, cells) for cp in info["codepoints"]}
        glyphs[name] = info

    head = font["head"]
    return {
        "font": font,
        "source": source,
        "glyphs": glyphs,
        "head": (head.xMin, head.xMax),
    }


def gdi_metrics(weight, variants):
    """GDI の TEXTMETRIC（1000px で作るので単位は UPM と同じ）。Windows 以外では None"""
    if sys.platform != "win32":
        return None
    from visualize_win_clipping import FR_PRIVATE, TEXTMETRICW, load_gdi

    gdi = load_gdi()
    fonts_dir = OUT / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for label, (x_min, x_max) in variants.items():
        # インストール済みの Utatane と混ざらないよう名前を変える
        family = f"UtaCell{label}{weight}"
        font = TTFont(DIST / f"Utatane-{weight}.ttf", recalcBBoxes=False)
        font.recalcBBoxes = False
        font["head"].xMin, font["head"].xMax = x_min, x_max
        rename(font, family)
        path = fonts_dir / f"{family}.ttf"
        font.save(path)
        gdi.AddFontResourceExW(str(path), FR_PRIVATE, None)
        hdc = gdi.CreateCompatibleDC(None)
        handle = gdi.CreateFontW(
            -1000, 0, 0, 0, CSS_WEIGHT[weight], 0, 0, 0, 1, 7, 0, 4, 0, family
        )
        gdi.SelectObject(hdc, handle)
        metrics = TEXTMETRICW()
        gdi.GetTextMetricsW(hdc, ctypes.byref(metrics))
        results[label] = (metrics.tmAveCharWidth, metrics.tmMaxCharWidth)
        gdi.DeleteObject(handle)
        gdi.DeleteDC(hdc)
        gdi.RemoveFontResourceExW(str(path), FR_PRIVATE, None)
    return results


# ---------------------------------------------------------------- 描画


def outline_path(font, name, scale=1.0):
    glyph_set = font.getGlyphSet()
    pen = SVGPathPen(glyph_set)
    glyph_set[name].draw(pen)
    transform = f"scale({scale},{-scale})"
    return f'<path d="{pen.getCommands()}" transform="{transform}"/>'


def glyph_svg(font, name, advance, x_min, x_max, scale=1.0, label=""):
    """セル（灰色の箱）とグリフ。セルの外に出た部分は赤で描く"""
    left = min(0, x_min) - 60
    right = max(advance, x_max) + 60
    width = right - left
    height = VIEW_TOP + VIEW_BOTTOM
    path = outline_path(font, name, scale)
    clip = f"cell-{advance}"
    return (
        f'<svg viewBox="{left} {-VIEW_TOP} {width} {height}"'
        f' width="{round(width * PX_PER_UNIT)}" height="{round(height * PX_PER_UNIT)}"'
        f' role="img" aria-label="{html.escape(label)}">'
        f'<rect class="cell" x="0" y="{-VIEW_TOP + 100}" width="{advance}" height="{height - 200}"/>'
        f'<line class="baseline" x1="{left}" x2="{right}" y1="0" y2="0"/>'
        f'<g class="out">{path}</g><g class="ink" clip-path="url(#{clip})">{path}</g>'
        "</svg>"
    )


def describe(info):
    if info["codepoints"]:
        return " ".join(
            f"U+{cp:04X} {unicodedata.name(chr(cp), '')}" for cp in info["codepoints"]
        )
    if info["inputs"]:
        return "、".join(f"{tag}:「{ch}」の代替" for tag, ch in info["inputs"])
    if info["features"]:
        return "GSUB " + " ".join(info["features"])
    return "どこからも使われない"


def reach(info):
    if info["codepoints"]:
        return "cmap"
    if info["features"]:
        return "gsub"
    return "none"


REACH_LABEL = {
    "cmap": "文字として入力できる",
    "gsub": "GSUB の代替字形",
    "none": "どこからも使われない",
}


def range_chart(rows, head, advance=1000):
    """字面全体の範囲を広げているグリフを数直線上の棒で示す"""
    x_min, x_max = head
    left, right = x_min - 100, x_max + 100
    label_w, row_h, scale = 230, 22, 0.16
    width = label_w + (right - left) * scale + 20
    height = row_h * len(rows) + 50

    def x(v):
        return label_w + (v - left) * scale

    parts = [
        f'<svg class="range" viewBox="0 0 {width:.0f} {height}" width="{width:.0f}" height="{height}" role="img" aria-label="字面全体の範囲">',
        f'<rect class="cellband" x="{x(0):.1f}" y="0" width="{advance * scale:.1f}" height="{height - 30}"/>',
    ]
    for v in sorted({x_min, 0, 500, 1000, x_max}):
        parts.append(
            f'<line class="tick" x1="{x(v):.1f}" x2="{x(v):.1f}" y1="0" y2="{height - 30}"/>'
            f'<text class="axis" x="{x(v):.1f}" y="{height - 14}" text-anchor="middle">{v}</text>'
        )
    for i, (label, lo, hi, kind) in enumerate(rows):
        y = 8 + i * row_h
        parts.append(
            f'<text class="label" x="{label_w - 8}" y="{y + 12}" text-anchor="end">{html.escape(label)}</text>'
            f'<rect class="bar {kind}" x="{x(lo):.1f}" y="{y}" width="{max(2, (hi - lo) * scale):.1f}" height="{row_h - 8}" rx="3"/>'
        )
    parts.append("</svg>")
    return "".join(parts)


def head_section(weight, data, gdi):
    glyphs = data["glyphs"].values()
    head = data["head"]
    fixed = [g for g in glyphs if not g["bug"]]
    fixed_head = (min(g["x_min"] for g in fixed), max(g["x_max"] for g in fixed))
    reachable = [g for g in fixed if reach(g) != "none"]
    reachable_head = (
        min(g["x_min"] for g in reachable),
        max(g["x_max"] for g in reachable),
    )

    # 左端・右端を決めているグリフ（同じ範囲のものはまとめる）
    groups = defaultdict(list)
    for g in glyphs:
        groups[(g["x_min"], g["x_max"])].append(g)
    extremes = sorted(groups.items(), key=lambda kv: kv[0][0])[:6]
    extremes += sorted(groups.items(), key=lambda kv: -kv[0][1])[:6]
    rows = []
    for (lo, hi), members in extremes:
        kind = "bug" if members[0]["bug"] else "ok"
        rows.append((f"{members[0]['name']} ほか{len(members)}個", lo, hi, kind))
    rows.append(("誤りを除いた全体", *fixed_head, "fixed"))

    gdi_rows = ""
    if gdi:
        gdi_rows = (
            f"<tr><th>GDI の tmMaxCharWidth（実測）</th><td>{gdi['current'][1]}</td>"
            f"<td>{gdi['fixed'][1]}</td><td>{gdi['reachable'][1]}</td></tr>"
            f"<tr><th>GDI の tmAveCharWidth（実測）</th><td>{gdi['current'][0]}</td>"
            f"<td>{gdi['fixed'][0]}</td><td>{gdi['reachable'][0]}</td></tr>"
        )
    return (
        f"""
<h3>{weight}</h3>
<table class="nums"><thead><tr><th></th><th>現状</th><th>誤りの影響を除いた場合</th><th>さらに使われないグリフも除いた場合</th></tr></thead>
<tr><th>head xMin 〜 xMax</th><td>{head[0]} 〜 {head[1]}</td><td>{fixed_head[0]} 〜 {fixed_head[1]}</td><td>{reachable_head[0]} 〜 {reachable_head[1]}</td></tr>
<tr><th>xMax − xMin</th><td>{head[1] - head[0]}</td><td>{fixed_head[1] - fixed_head[0]}</td><td>{reachable_head[1] - reachable_head[0]}</td></tr>
{gdi_rows}
</table>
<figure>{range_chart(rows, head)}
<figcaption>灰色の帯が全角のセル（0〜1000）。<span class="sw bug"></span>幅調整の誤りでずれたグリフ、
<span class="sw ok"></span>それ以外、<span class="sw fixed"></span>誤りの影響を受けたグリフを除いた範囲。</figcaption></figure>
""",
        (fixed_head, reachable_head),
    )


def bug_section(datas):
    weight = WEIGHTS[0]
    data = datas[weight]
    bug = [g for g in data["glyphs"].values() if g["bug"]]
    if not bug:
        return (
            "<p>該当するグリフはない（<code>improved_width_adjustment()</code> は、片方の余白が負のとき"
            "幅の増減を左右に半分ずつ配る）。</p>"
        )
    counts = {
        w: Counter(reach(g) for g in datas[w]["glyphs"].values() if g["bug"])
        for w in WEIGHTS
    }
    example = max(bug, key=lambda g: g["over"])
    b = example["bug"]
    new_total = b["lsb"] + b["rsb"] + example["advance"] - b["width"]
    count_rows = "".join(
        f"<tr><th>{REACH_LABEL[k]}</th>"
        + "".join(f"<td>{counts[w][k]}</td>" for w in WEIGHTS)
        + "</tr>"
        for k in REACH_LABEL
    )
    cards = []
    for g in sorted(bug, key=lambda g: (reach(g) != "cmap", -g["over"])):
        if reach(g) == "none" and g["over"] < 200:
            continue
        s_min, s_max, s_adv = g["bug"]["source"]
        before = glyph_svg(
            data["source"],
            g["name"],
            round(s_adv * JP_SCALE),
            round(s_min * JP_SCALE),
            round(s_max * JP_SCALE),
            JP_SCALE,
            "縮小直後",
        )
        after = glyph_svg(
            data["font"], g["name"], g["advance"], g["x_min"], g["x_max"], 1, "現状"
        )
        cards.append(
            f'<div class="card bugcard" data-reach="{reach(g)}"><div class="pair"><div>{before}<small>縮小直後</small></div>'
            f"<div>{after}<small>現状</small></div></div>"
            f"<b>{g['name']}</b> <span class='tag {reach(g)}'>{REACH_LABEL[reach(g)]}</span>"
            f"<small>{html.escape(describe(g))}</small>"
            f"<small>左右の余白 {g['bug']['lsb']:.0f} / {g['bug']['rsb']:.0f} → 配分比 {g['bug']['ratio']:.1f}"
            f"、現状 {g['x_min']}〜{g['x_max']}（幅 {g['advance']}）</small></div>"
        )
    shown = len(cards)
    return f"""
<p><code>improved_width_adjustment()</code> は、幅を変えるときに左右の余白を元の比率で配分する。
比率は <code>左の余白 ÷ (左 + 右)</code> だが、片方が負で合計が正（ほぼ 0）のとき、比率が 0〜1 の範囲を大きく外れる。</p>
<p class="example">例: {weight} の {example["name"]}（{html.escape(describe(example))}）。縮小直後の余白は左 {b["lsb"]:.1f} / 右 {b["rsb"]:.1f}、
合計 {b["lsb"] + b["rsb"]:.1f}。比率は {b["lsb"]:.1f} ÷ {b["lsb"] + b["rsb"]:.1f} = <strong>{b["ratio"]:.1f}</strong>。
幅を {b["width"]:.0f} → {example["advance"]} にすると余白の合計は {new_total:.1f} になり、左の余白は {new_total:.1f} × {b["ratio"]:.1f} ≒ <strong>{b["predicted"]}</strong>（実際の値は {example["x_min"]}。比率が丸めの影響を強く受けるため少し違う）。
本来は 0 付近に置かれるはずのグリフが、セルの左 {-example["x_min"]} 単位まで動く。</p>
<table class="nums"><thead><tr><th>影響を受けたグリフ</th>{"".join(f"<th>{w}</th>" for w in WEIGHTS)}</tr></thead>{count_rows}</table>
<p class="muted">判定: やさしさゴシックの余白（{JP_SCALE:.3f} 倍に縮小後）の片方が負で合計が正、かつ現状の左端がこの式の結果とほぼ一致するもの
（合計がほぼ 0 の割り算なので、FontForge 内部の丸めで数%ずれる。そのぶんは許容する）。
入力できる文字（ラテン文字など）の多くは、あとの幅の方針（<code>apply_width_policy()</code>）で収め直されているので含まない。</p>
<details open><summary>{weight} の該当グリフ（入力できる文字・GSUB の代替字形はすべて、使われないものはずれが 200 以上のもの。{shown} 件）</summary>
<div class="controls"><button type="button" data-reach="all" aria-pressed="true">すべて</button>
{"".join(f'<button type="button" data-reach="{k}" aria-pressed="false">{v}</button>' for k, v in REACH_LABEL.items())}</div>
<div class="grid">{"".join(cards)}</div></details>
"""


CAUSE_LABEL = {
    "bug": "幅調整の誤り",
    "wide": "やさしさゴシックの字形が幅より広い",
    "latin": "Ubuntu Mono の字形",
}


def overflow_section(datas):
    rows = defaultdict(dict)
    for weight in WEIGHTS:
        for g in datas[weight]["glyphs"].values():
            if not g["codepoints"] or g["over"] <= 0 or not g["advance"]:
                continue
            cause = "bug" if g["bug"] else g["origin"]
            cause = "wide" if cause == "jp" else cause
            rows[g["codepoints"][0]][weight] = (g, cause)
    totals = {w: Counter() for w in WEIGHTS}
    body = []
    for cp, per_weight in sorted(
        rows.items(), key=lambda kv: -max(g["over"] for g, _ in kv[1].values())
    ):
        cause = next(iter(per_weight.values()))[1]
        for weight, (g, c) in per_weight.items():
            totals[weight][c] += 1
        cells = next(iter(per_weight.values()))[0].get("cells", {None})
        policy = (
            "なし（元の幅から決める）"
            if cells == {None}
            else " / ".join(str(c) for c in cells if c is not None) + " セル"
        )
        figs = []
        for weight in WEIGHTS:
            if weight not in per_weight:
                figs.append("<td class='muted'>はみ出さない</td>")
                continue
            g, _ = per_weight[weight]
            svg = glyph_svg(
                datas[weight]["font"],
                g["name"],
                g["advance"],
                g["x_min"],
                g["x_max"],
                1,
                chr(cp),
            )
            figs.append(
                f"<td>{svg}<small>{g['x_min']}〜{g['x_max']}（幅 {g['advance']}）、はみ出し {g['over']:.0f}</small></td>"
            )
        character = chr(cp)
        body.append(
            f"<tr data-cause='{cause}'><th scope='row'><span class='char'>{html.escape(character)}</span>U+{cp:04X}"
            f"<small>{html.escape(unicodedata.name(character, ''))}</small>"
            f"<small>東アジアの幅 {unicodedata.east_asian_width(character)}、幅の方針 {policy}</small></th>"
            f"<td><span class='tag {cause}'>{CAUSE_LABEL[cause]}</span></td>{''.join(figs)}</tr>"
        )
    summary = "".join(
        f"<tr><th>{label}</th>"
        + "".join(f"<td>{totals[w][c]}</td>" for w in WEIGHTS)
        + "</tr>"
        for c, label in CAUSE_LABEL.items()
    )
    buttons = "".join(
        f'<button type="button" data-cause="{c}" aria-pressed="false">{label}</button>'
        for c, label in CAUSE_LABEL.items()
    )
    return f"""
<table class="nums"><thead><tr><th>原因</th>{"".join(f"<th>{w}</th>" for w in WEIGHTS)}</tr></thead>{summary}</table>
<div class="controls"><button type="button" data-cause="all" aria-pressed="true">すべて</button>{buttons}</div>
<div class="table-wrap"><table class="list"><thead><tr><th>文字</th><th>原因</th>{"".join(f"<th>{w}</th>" for w in WEIGHTS)}</tr></thead>
<tbody>{"".join(body)}</tbody></table></div>
"""


def samples_section(datas):
    text = "".join(SAMPLES)
    rules, lines = [], []
    for weight in WEIGHTS:
        family = f"uta-{weight}"
        rules.append(webfont(TTFont(DIST / f"Utatane-{weight}.ttf"), text, family))
        for sample in SAMPLES:
            lines.append(
                f"<div class='sample' style=\"font-family:'{family}'\"><span class='w'>{weight}</span>"
                f"<span class='grid-text'>{html.escape(sample)}</span></div>"
            )
    return "".join(rules), "".join(lines)


def main():
    cells = mplus_cells()
    datas = {weight: collect(weight, cells) for weight in WEIGHTS}
    heads, metrics = [], {}
    for weight in WEIGHTS:
        section, (fixed, reachable) = head_section(weight, datas[weight], None)
        gdi = gdi_metrics(
            weight,
            {
                "current": datas[weight]["head"],
                "fixed": fixed,
                "reachable": reachable,
            },
        )
        if gdi:
            section, _ = head_section(weight, datas[weight], gdi)
        metrics[weight] = gdi
        heads.append(section)
    font_rules, sample_lines = samples_section(datas)
    page = (
        TEMPLATE.replace("{{HEAD}}", "".join(heads))
        .replace("{{BUG}}", bug_section(datas))
        .replace("{{OVERFLOW}}", overflow_section(datas))
        .replace("{{SAMPLES}}", sample_lines)
    )
    # base64 の中身が置換キーと衝突しないよう、フォントは最後に入れる
    page = page.replace("{{FONT_RULES}}", font_rules)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "cell_overflow.html"
    path.write_text(page, encoding="utf-8")
    print(f"HTML: {path}")
    for weight, gdi in metrics.items():
        if gdi:
            print(weight, "tmAveCharWidth / tmMaxCharWidth:", gdi)


TEMPLATE = """<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Utatane セルからはみ出すグリフ</title>
<style>
{{FONT_RULES}}
:root{color:#192b30;background:#f6f8f7;font:15px/1.55 system-ui,sans-serif}
body{width:min(1450px,calc(100% - 32px));margin:20px auto}h1{margin:0;font-size:29px}h2{font-size:20px;margin:30px 0 6px}h3{margin:16px 0 4px}
p{margin:5px 0 10px;max-width:1100px}.muted,small{color:#52666b;font-size:13px}small{display:block}
code{background:#e6efed;padding:0 4px;border-radius:3px}
table{border-collapse:collapse;background:white}th,td{padding:5px 10px;border-bottom:1px solid #d8e1df;text-align:left;vertical-align:middle}
thead{background:#e6efed}table.nums td{text-align:right;font-variant-numeric:tabular-nums}
.table-wrap{overflow-x:auto}table.list{width:100%}table.list th[scope=row]{width:22%}
.char{display:block;font-size:26px;line-height:1.2;font-family:'uta-Regular',sans-serif}
figure{margin:8px 0;background:white;border:1px solid #d8e1df;border-radius:6px;padding:8px;overflow-x:auto}
figcaption{color:#52666b;font-size:13px}
svg{display:block;overflow:visible}svg .cell{fill:#eef4f2;stroke:#8aa39d;stroke-width:6}
svg .baseline{stroke:#afc5bf;stroke-width:4;stroke-dasharray:24 18}svg .out{fill:#d03b3b}svg .ink{fill:#16322e}
svg.range text{font-size:12px;fill:#33494e}svg.range .cellband{fill:#e6efed}svg.range .tick{stroke:#c3d2ce;stroke-width:1}
svg.range .bar.bug{fill:#d03b3b}svg.range .bar.ok{fill:#2a78d6}svg.range .bar.fixed{fill:#16322e}
.sw{display:inline-block;width:12px;height:12px;border-radius:2px;vertical-align:-1px;margin:0 3px 0 8px}
.sw.bug{background:#d03b3b}.sw.ok{background:#2a78d6}.sw.fixed{background:#16322e}
.example{background:white;border-left:4px solid #d03b3b;padding:8px 12px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:10px;margin-top:8px}
.card{background:white;border:1px solid #d8e1df;border-radius:6px;padding:8px 12px}.pair{display:flex;gap:16px;align-items:flex-end;overflow-x:auto}
.tag{display:inline-block;padding:0 6px;border-radius:4px;font-size:12px;background:#e6efed;color:#33494e}
.tag.bug,.tag.cmap{background:#d03b3b;color:white}.tag.wide{background:#f3c6b5;color:#5a1f0e}.tag.gsub{background:#f3c6b5;color:#5a1f0e}
button{font:inherit;padding:3px 12px;border-radius:4px;border:1px solid #afc5bf;background:white;color:inherit}
button[aria-pressed=true]{background:#12685e;color:white;border-color:#12685e}
.controls{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
.samples{background:white;border:1px solid #d8e1df;border-radius:6px;padding:10px 14px;display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:6px 20px}
.sample{display:flex;align-items:center;gap:10px}.sample .w{width:60px;font:13px system-ui;color:#52666b}
.grid-text{font-size:48px;line-height:1.25;background-image:linear-gradient(to right,#c3d2ce 1px,transparent 1px);background-size:.5em 100%;
padding-right:1px;box-shadow:inset -1px 0 #c3d2ce}
[hidden]{display:none!important}
</style>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<clipPath id="cell-500" clipPathUnits="userSpaceOnUse"><rect x="0" y="-5000" width="500" height="10000"/></clipPath>
<clipPath id="cell-1000" clipPathUnits="userSpaceOnUse"><rect x="0" y="-5000" width="1000" height="10000"/></clipPath>
</defs></svg>
<h1>Utatane セルからはみ出すグリフ</h1>
<p>数値は 1000 UPM の単位。グリフの図は、灰色の箱が送り幅のセル、<strong style="color:#d03b3b">赤</strong>がセルの外に出た部分。</p>

<h2>ブラウザーでの見え方</h2>
<p>縦線は半角（0.5em）ごとの区切り。≦ ≧ は字形がセルいっぱいなので隣の文字と接する（≤ は Ubuntu Mono の字形で余白がある）。</p>
<div class="samples">{{SAMPLES}}</div>

<h2>1. 字面全体の範囲（head の xMin / xMax）と GDI の最大文字幅</h2>
<p>GDI の <code>tmMaxCharWidth</code> は head の <code>xMax − xMin</code> から作られる（head だけを書き換えたフォントで値が変わることを実測で確認。
hhea の minLeftSideBearing / xMaxExtent を書き換えても変わらない）。head の範囲はすべてのグリフから計算されるので、
cmap に無いグリフでも、遠くへずれていれば値が大きくなる。下の「誤りの影響を除いた場合」は、該当グリフを除いて計算した目安。</p>
{{HEAD}}

<h2>2. 幅調整の誤り（<code>improved_width_adjustment()</code>）</h2>
{{BUG}}

<h2>3. セルからはみ出す入力可能な文字</h2>
<p>cmap から届くグリフのうち、輪郭が送り幅のセル（0〜幅）の外に出るもの。Ubuntu Mono の字形（ギリシャ文字の大文字につく気息記号など）は、
<code>apply_width_policy()</code> が意図して残している。やさしさゴシックの記号のうち、東アジアの幅が A（あいまい）で M+ に無いものは
幅の方針が決まらず（<code>expected_cells()</code> が None）、元の幅から半角に決まったあと、はみ出しを収め直す処理が働かない。</p>
{{OVERFLOW}}

<script>
function wire(attr, scope, items) {
  const buttons = [...scope.querySelectorAll(`button[data-${attr}]`)];
  buttons.forEach(b => b.addEventListener('click', () => {
    buttons.forEach(x => x.setAttribute('aria-pressed', x === b));
    const value = b.dataset[attr];
    items().forEach(el => el.hidden = value !== 'all' && el.dataset[attr] !== value);
  }));
}
document.querySelectorAll('details').forEach(d => wire('reach', d, () => d.querySelectorAll('.bugcard')));
wire('cause', document, () => document.querySelectorAll('tr[data-cause]'));
</script>
"""


if __name__ == "__main__":
    main()
