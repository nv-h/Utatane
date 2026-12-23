#!/usr/bin/env python
"""生成済みフォント（dist/）のグリフを検査する。

FontForge の Python で実行する:
    fontforge -lang=py -script test/test_glyphs.py
"""

import unittest
from pathlib import Path

import fontforge

DIST = Path(__file__).resolve().parents[1] / "dist"
FONT_FILES = ("Utatane-Regular.ttf", "Utatane-Bold.ttf")
ALLOWED_ADVANCES = {0, 500, 1000}


def encoded_glyphs(font):
    return [g for g in font.glyphs() if g.unicode >= 0 and g.isWorthOutputting()]


def describe(glyph, detail):
    return f"U+{glyph.unicode:04X} {glyph.glyphname}: {detail}"


def jp04_alternates(font):
    """jp04 の置換: {置換前の文字コード: 置換先のグリフ名}（utatane.py と同じ）"""
    subtables = set()
    for lookup in font.gsub_lookups:
        if any(tag == "jp04" for tag, _ in font.getLookupInfo(lookup)[2]):
            subtables.update(font.getLookupSubtables(lookup))
    alternates = {}
    for glyph in font.glyphs():
        if glyph.unicode < 0:
            continue
        for possub in glyph.getPosSub("*"):
            if possub[0] in subtables and possub[1] == "Substitution":
                alternates[glyph.unicode] = possub[2]
    return alternates


class TestGlyphs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = {}
        for name in FONT_FILES:
            path = DIST / name
            if not path.is_file():
                raise unittest.SkipTest(
                    f"{path} がありません。先に utatane.py でフォントを生成してください"
                )
            cls.fonts[name] = fontforge.open(str(path))

    @classmethod
    def tearDownClass(cls):
        for font in cls.fonts.values():
            font.close()

    def test_advance_widths(self):
        """送り幅は 0（結合記号）・500（半角）・1000（全角）のいずれか"""
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                wrong = [
                    describe(g, g.width)
                    for g in encoded_glyphs(font)
                    if g.width not in ALLOWED_ADVANCES
                ]
                self.assertEqual([], wrong)

    def test_within_win_metrics(self):
        """輪郭が usWinAscent / usWinDescent の範囲に収まる（Windows の GDI で欠けない）

        --no-fit-win-metrics で生成したフォントでは失敗する。
        """
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                top, bottom = font.os2_winascent, font.os2_windescent
                outside = []
                for g in encoded_glyphs(font):
                    _, y_min, _, y_max = g.boundingBox()
                    if y_max > top or y_min < -bottom:
                        outside.append(describe(g, f"{y_min:.0f}〜{y_max:.0f}"))
                self.assertEqual([], outside)

    def test_japanese_source_within_cell(self):
        """やさしさゴシック・M+ 由来（Identity.*）の文字は、輪郭がセル（0〜送り幅）に収まる

        Ubuntu Mono 由来の字形のはみ出し（ギリシャ文字の気息記号など）は意図したものなので対象外。
        """
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                outside = []
                for g in encoded_glyphs(font):
                    if not g.glyphname.startswith("Identity.") or g.width == 0:
                        continue
                    x_min, _, x_max, _ = g.boundingBox()
                    if x_min < 0 or x_max > g.width:
                        outside.append(describe(g, f"{x_min:.0f}〜{x_max:.0f}"))
                self.assertEqual([], outside)

    def test_outline_within_two_cells(self):
        """輪郭の幅が全角（1000）に収まる"""
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                too_wide = []
                for g in encoded_glyphs(font):
                    x_min, _, x_max, _ = g.boundingBox()
                    if x_max - x_min > font.em:
                        too_wide.append(describe(g, f"{x_max - x_min:.0f}"))
                self.assertEqual([], too_wide)

    def test_jp04_forms(self):
        """jp04（JIS2004 字形）の置換先150字がそろい、全角のセルと win の範囲に収まる

        cmap に無い字形なので、ほかのテストでは調べていない。
        """
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                alternates = jp04_alternates(font)
                self.assertEqual(150, len(alternates))
                top, bottom = font.os2_winascent, font.os2_windescent
                wrong = []
                for codepoint, glyphname in sorted(alternates.items()):
                    g = font[glyphname]
                    x_min, y_min, x_max, y_max = g.boundingBox()
                    if (
                        g.width != 1000
                        or x_min < 0
                        or x_max > 1000
                        or y_max > top
                        or y_min < -bottom
                    ):
                        wrong.append(
                            f"U+{codepoint:04X} {glyphname}: 幅 {g.width}、"
                            f"{x_min:.0f},{y_min:.0f}〜{x_max:.0f},{y_max:.0f}"
                        )
                self.assertEqual([], wrong)

    def test_variation_sequences(self):
        """異体字シーケンス263件があり、すべて元の字の jp04 の置換先を指す"""
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                alternates = jp04_alternates(font)
                sequences = [
                    (codepoint, selector, g.glyphname)
                    for g in font.glyphs()
                    for codepoint, selector, _ in g.altuni or ()
                    if selector != -1
                ]
                self.assertEqual(263, len(sequences))
                wrong = [
                    f"U+{codepoint:04X} U+{selector:04X}: {glyphname}"
                    for codepoint, selector, glyphname in sequences
                    if alternates.get(codepoint) != glyphname
                ]
                self.assertEqual([], wrong)

    def test_kanji_kou_keeps_full_size_outline(self):
        """航は細い突起による縮小で字面がつぶれない"""
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                x_min, _, x_max, _ = font[0x822A].boundingBox()
                self.assertGreaterEqual(x_max - x_min, font.em * 0.7)

    def test_box_drawing_and_braille(self):
        """罫線素片128字と点字256字がすべてあり、半角の幅を持つ"""
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                widths = {g.unicode: g.width for g in encoded_glyphs(font)}
                codepoints = [*range(0x2500, 0x2580), *range(0x2800, 0x2900)]
                wrong = [f"U+{c:04X}" for c in codepoints if widths.get(c) != 500]
                self.assertEqual([], wrong)

    def test_drawn_lines_join_existing_lines(self):
        """描いた罫線は、セルの端で M+ 由来の ─ ━ │ ┃ と同じ位置・太さになる"""
        # 文字: (左, 右, 上, 下) の端でつながる相手。None はその端に届かない
        expected = {
            "╭": (None, "─", None, "│"),
            "╮": ("─", None, None, "│"),
            "╯": ("─", None, "│", None),
            "╰": (None, "─", "│", None),
            "╴": ("─", None, None, None),
            "╵": (None, None, "│", None),
            "╶": (None, "─", None, None),
            "╷": (None, None, None, "│"),
            "╸": ("━", None, None, None),
            "╹": (None, None, "┃", None),
            "╺": (None, "━", None, None),
            "╻": (None, None, None, "┃"),
            "╼": ("─", "━", None, None),
            "╽": (None, None, "│", "┃"),
            "╾": ("━", "─", None, None),
            "╿": (None, None, "┃", "│"),
        }

        def edges(font, character):
            """左・右・上・下の端にある点の範囲"""
            points = [p for c in font[ord(character)].foreground for p in c]
            sides = (("x", 0), ("x", 500), ("y", 800), ("y", -200))
            result = []
            for axis, value in sides:
                other = "y" if axis == "x" else "x"
                on = [getattr(p, other) for p in points if getattr(p, axis) == value]
                result.append((min(on), max(on)) if on else None)
            return result

        for name, font in self.fonts.items():
            with self.subTest(font=name):
                wrong = []
                for character, neighbors in expected.items():
                    actual = edges(font, character)
                    wanted = [
                        edges(font, neighbor)[side] if neighbor else None
                        for side, neighbor in enumerate(neighbors)
                    ]
                    if actual != wanted:
                        wrong.append(f"{character}: {actual} != {wanted}")
                self.assertEqual([], wrong)

    def test_braille_dots(self):
        """点字は、文字コードのビットが立っている点だけを、正しい位置に持つ"""
        grid = ((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3))
        for name, font in self.fonts.items():
            with self.subTest(font=name):
                wrong = []
                for codepoint in range(0x2800, 0x2900):
                    centers = set()
                    for contour in font[codepoint].foreground:
                        x_min, y_min, x_max, y_max = contour.boundingBox()
                        centers.add(((x_min + x_max) / 2, (y_min + y_max) / 2))
                    dots = {
                        (125 + 250 * column, 675 - 250 * row)
                        for bit, (column, row) in enumerate(grid)
                        if codepoint >> bit & 1
                    }
                    if centers != dots:
                        wrong.append(f"U+{codepoint:04X}")
                self.assertEqual([], wrong)


if __name__ == "__main__":
    unittest.main()
