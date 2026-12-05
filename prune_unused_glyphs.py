"""生成した TrueType フォントから、どこからも使われないグリフを取り除く。

文字（cmap）から届かず、GSUB の置換や合成グリフの部品としても使われないグリフは描画されない。
ただし head の字面範囲（GDI の tmMaxCharWidth になる）を広げ、ファイルを大きくする。
やさしさゴシックの縦書き用・旧字形などのうち、マージで置換の規則が無くなったものが該当する。

fontTools の subset で、cmap のすべての文字と GSUB の全機能から届くグリフだけを残す。
それ以外（名前、ヒンティング、OS/2 の範囲ビットなど）は変えない。
subset は Mac 用の cmap（platformID 1）を空にするので、元の対応を戻す。

utatane.py から呼ばれる（fontTools が要るので、FontForge ではなく uv の Python で実行する）:
    python prune_unused_glyphs.py dist/Utatane-Regular.ttf
"""

import copy
import sys

from fontTools import subset
from fontTools.ttLib import TTFont


def options():
    o = subset.Options()
    o.layout_features = ["*"]
    o.layout_scripts = ["*"]
    o.name_IDs = ["*"]
    o.name_languages = ["*"]
    o.name_legacy = True
    o.legacy_cmap = True
    o.symbol_cmap = True
    o.glyph_names = True
    o.notdef_glyph = True
    o.notdef_outline = True
    o.recommended_glyphs = True
    o.hinting = True
    o.legacy_kern = True
    o.prune_unicode_ranges = False
    o.prune_codepage_ranges = False
    o.passthrough_tables = True
    o.drop_tables = []
    o.recalc_bounds = True
    o.recalc_timestamp = False
    o.recalc_average_width = False
    return o


def prune(path):
    font = TTFont(path)
    before = set(font.getGlyphOrder())
    # subset が書き換えるので、Mac 用 cmap は先に複製しておく
    legacy = [copy.deepcopy(t) for t in font["cmap"].tables if t.platformID == 1]

    subsetter = subset.Subsetter(options())
    subsetter.populate(unicodes=font.getBestCmap().keys())
    subsetter.subset(font)

    kept = set(font.getGlyphOrder())
    cmap = font["cmap"]
    cmap.tables = [t for t in cmap.tables if t.platformID != 1]
    for table in legacy:
        table.cmap = {code: name for code, name in table.cmap.items() if name in kept}
        cmap.tables.append(table)
    cmap.tables.sort(key=lambda t: (t.platformID, t.platEncID, t.language))

    font.save(path)
    return sorted(before - kept)


def main():
    for path in sys.argv[1:]:
        removed = prune(path)
        print(f"{path}: removed {len(removed)} unused glyphs")


if __name__ == "__main__":
    main()
