"""M+ 1m に無い罫線素片23字と点字256字を、単純な図形として描く。

線の太さ・中心・端は、フォントに入っている ─ ━ │ ┃ から読むので、M+ 由来の罫線と
ずれずにつながる（Regular は 46 / 146、Bold は 60 / 180）。
- 角丸（╭╮╯╰）: 半角セルに入る最大の円弧（線の中心で半径250）と、残りの縦線
- 破線: 1セルに2本。セルをまたいでも等間隔に並ぶ
- 斜線: 上下の辺が水平な平行四辺形。斜めの隣のセルと同じ幅でつながるよう、左右に少しはみ出す
- 点字: 横2 x 縦4 の丸。間隔は縦横とも250で、セルをまたいでも等間隔。直径は太い罫線の太さ

FontForge のフォントが2次曲線（TrueType）になってから draw() を呼ぶ。
"""

import math

import fontforge

HALF = 500
DASH_GAP = 100

BRAILLE = range(0x2800, 0x2900)
# 点字の点1〜8（下位ビットから）の列と行
BRAILLE_DOTS = ((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3))
DOT_PITCH = 250

# 円弧を45度ずつの2次曲線にするときの、制御点の位置（半径に対する比）
ARC_CONTROL = math.tan(math.pi / 8)


def rectangle(x_min, y_min, x_max, y_max):
    return [(x_min, y_min), (x_min, y_max), (x_max, y_max), (x_max, y_min)]


def quarter_arc(center, start, end):
    """center を中心とする四分円の制御点2つ（間の点は省略できる）。3つ目の値は曲線上の点か"""
    (cx, cy), (sx, sy), (ex, ey) = center, start, end
    k = ARC_CONTROL
    return [
        (round(sx + (ex - cx) * k), round(sy + (ey - cy) * k), False),
        (round(ex + (sx - cx) * k), round(ey + (sy - cy) * k), False),
    ]


def circle(cx, cy, radius):
    corners = [(cx, cy + radius), (cx + radius, cy), (cx, cy - radius)]
    corners.append((cx - radius, cy))
    points = []
    for start, end in zip(corners, corners[1:] + corners[:1]):
        points += [start, *quarter_arc((cx, cy), start, end)]
    return points


class Lines:
    """罫線の寸法。細い線・太い線の縁の座標と、セルの上下の端"""

    def __init__(self, font):
        # 合成中のフォントは font[番号] が文字コードと一致しないので、文字コードの対応を作る
        glyphs = {glyph.unicode: glyph for glyph in font.glyphs()}

        def box(codepoint):
            return tuple(round(v) for v in glyphs[codepoint].boundingBox())

        light_h, heavy_h, light_v, heavy_v = map(box, (0x2500, 0x2501, 0x2502, 0x2503))
        # [太いか] で引く
        self.rows = ((light_h[1], light_h[3]), (heavy_h[1], heavy_h[3]))
        self.columns = ((light_v[0], light_v[2]), (heavy_v[0], heavy_v[2]))
        self.bottom, self.top = light_v[1], light_v[3]
        self.x = sum(self.columns[0]) // 2
        self.y = sum(self.rows[0]) // 2


def dashes(lines, vertical, heavy):
    low, high = (lines.columns if vertical else lines.rows)[heavy]
    start, end = (lines.bottom, lines.top) if vertical else (0, HALF)
    pitch = (end - start) // 2
    contours = []
    for a in (start, start + pitch):
        a, b = a + DASH_GAP // 2, a + pitch - DASH_GAP // 2
        contours.append(
            rectangle(low, a, high, b) if vertical else rectangle(a, low, b, high)
        )
    return contours


def arc_corner(lines, right, down):
    """細い角丸。横線がセルの右（左）端へ、縦線が下（上）端へ抜ける"""
    x_edge = HALF if right else 0
    y_edge = lines.bottom if down else lines.top
    radius = abs(x_edge - lines.x)
    center = (x_edge, lines.y - radius if down else lines.y + radius)
    # 円弧の中心から遠い側（外側）の縁と、近い側（内側）の縁
    outer_x, inner_x = lines.columns[0] if right else lines.columns[0][::-1]
    inner_y, outer_y = lines.rows[0] if down else lines.rows[0][::-1]
    outer = ((x_edge, outer_y), (outer_x, center[1]))
    inner = ((inner_x, center[1]), (x_edge, inner_y))
    return [
        [
            outer[0],
            *quarter_arc(center, *outer),
            outer[1],
            (outer_x, y_edge),
            (inner_x, y_edge),
            inner[0],
            *quarter_arc(center, *inner),
            inner[1],
        ]
    ]


def diagonal_offset(lines):
    """斜線の太さを細い罫線と同じにしたときの、水平方向の幅の半分"""
    thickness = lines.rows[0][1] - lines.rows[0][0]
    height = lines.top - lines.bottom
    return round(thickness / 2 * math.hypot(HALF, height) / height)


def diagonal(lines, rising):
    d = diagonal_offset(lines)
    low, high = (0, HALF) if rising else (HALF, 0)
    return [
        [
            (low - d, lines.bottom),
            (high - d, lines.top),
            (high + d, lines.top),
            (low + d, lines.bottom),
        ]
    ]


def cross(lines):
    d = diagonal_offset(lines)
    x, y = lines.x, lines.y
    # 斜線の縁どうしが交わる、上下のくぼみまでの高さ
    dy = round(d * (lines.top - lines.bottom) / HALF)
    return [
        [
            (-d, lines.top),
            (d, lines.top),
            (x, y + dy),
            (HALF - d, lines.top),
            (HALF + d, lines.top),
            (x + d, y),
            (HALF + d, lines.bottom),
            (HALF - d, lines.bottom),
            (x, y - dy),
            (d, lines.bottom),
            (-d, lines.bottom),
            (x - d, y),
        ]
    ]


def half_line(lines, vertical, first, second):
    """セルの中央で終わる線、または中央で太さの変わる線

    first は左（縦線なら上）、second は右（下）。None = 無し、False = 細い、True = 太い
    """
    if vertical:
        edges = (lines.top, lines.y, lines.bottom)
        sides = lines.columns
    else:
        edges = (0, lines.x, HALF)
        sides = lines.rows
    low, high = [], []
    for weight, start, end in ((first, *edges[:2]), (second, *edges[1:])):
        if weight is not None:
            a, b = sides[weight]
            low += [(start, a), (end, a)]
            high += [(start, b), (end, b)]
    points = low + high[::-1]
    return [[(across, along) for along, across in points] if vertical else points]


def box_drawing(lines):
    light, heavy = False, True
    return {
        0x254C: dashes(lines, vertical=False, heavy=False),  # ╌
        0x254D: dashes(lines, vertical=False, heavy=True),  # ╍
        0x254E: dashes(lines, vertical=True, heavy=False),  # ╎
        0x254F: dashes(lines, vertical=True, heavy=True),  # ╏
        0x256D: arc_corner(lines, right=True, down=True),  # ╭
        0x256E: arc_corner(lines, right=False, down=True),  # ╮
        0x256F: arc_corner(lines, right=False, down=False),  # ╯
        0x2570: arc_corner(lines, right=True, down=False),  # ╰
        0x2571: diagonal(lines, rising=True),  # ╱
        0x2572: diagonal(lines, rising=False),  # ╲
        0x2573: cross(lines),  # ╳
        0x2574: half_line(lines, False, light, None),  # ╴
        0x2575: half_line(lines, True, light, None),  # ╵
        0x2576: half_line(lines, False, None, light),  # ╶
        0x2577: half_line(lines, True, None, light),  # ╷
        0x2578: half_line(lines, False, heavy, None),  # ╸
        0x2579: half_line(lines, True, heavy, None),  # ╹
        0x257A: half_line(lines, False, None, heavy),  # ╺
        0x257B: half_line(lines, True, None, heavy),  # ╻
        0x257C: half_line(lines, False, light, heavy),  # ╼
        0x257D: half_line(lines, True, light, heavy),  # ╽
        0x257E: half_line(lines, False, heavy, light),  # ╾
        0x257F: half_line(lines, True, heavy, light),  # ╿
    }


def braille(lines):
    radius = (lines.rows[True][1] - lines.rows[True][0]) // 2
    dots = [
        circle(
            DOT_PITCH // 2 + column * DOT_PITCH,
            lines.top - DOT_PITCH // 2 - row * DOT_PITCH,
            radius,
        )
        for column, row in BRAILLE_DOTS
    ]
    return {
        codepoint: [dot for bit, dot in enumerate(dots) if codepoint >> bit & 1]
        for codepoint in BRAILLE
    }


def draw(font):
    """罫線23字と点字256字を描き、描いた字数を返す"""
    lines = Lines(font)
    outlines = {**box_drawing(lines), **braille(lines)}
    for codepoint, contours in outlines.items():
        glyph = font.createChar(codepoint, f"uni{codepoint:04X}")
        layer = fontforge.layer()
        layer.is_quadratic = True
        for points in contours:
            contour = fontforge.contour()
            contour.is_quadratic = True
            for x, y, *on_curve in points:
                contour += fontforge.point(x, y, not on_curve)
            contour.closed = True
            layer += contour
        glyph.foreground = layer
        glyph.correctDirection()
        glyph.width = HALF
    return len(outlines)
