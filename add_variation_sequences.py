"""生成した TrueType フォントに、異体字シーケンス（IVS。cmap format 14）を付ける。

M+ 1m は漢字の異体字を IVS で選べるが、FontForge での合成では引き継がれない。その字形の多くは
jp04（JIS2004 字形）の置換先と同じで、Utatane にも M+ 1m から作り直したものがある
（prepare_mplus_kanji.py）。そこで、M+ で IVS の字形が jp04 の置換先と同じものだけを、
Utatane の jp04 の置換先に対応付ける。Utatane に字形が無いもの（叉・釜・鍵 など17件）と、
基本の字形をそのまま指すもの（6件。対応が無くても同じ字形で表示される）は付けない。

utatane.py から呼ばれる（fontTools が要るので、FontForge ではなく uv の Python で実行する）:
    python add_variation_sequences.py sourceFonts/mplus-1m-regular.ttf dist/Utatane-Regular.ttf
"""

import sys

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

from prepare_mplus_kanji import jp04_alternates


def jp04_sequences(reference):
    """jp04 の置換先と同じ字形を指す異体字シーケンス: [(文字コード, 異体字セレクタ)]"""
    cmap = reference.getBestCmap()
    alternates = jp04_alternates(reference)
    return sorted(
        (codepoint, selector)
        for table in reference["cmap"].tables
        if table.format == 14
        for selector, entries in table.uvsDict.items()
        for codepoint, name in entries
        if name is not None and alternates.get(cmap.get(codepoint)) == name
    )


def add_sequences(font, sequences):
    """sequences を font の jp04 の置換先に対応付け、付けた数を返す"""
    cmap = font.getBestCmap()
    alternates = jp04_alternates(font)
    uvs = {}
    for codepoint, selector in sequences:
        # 字形が無ければ KeyError で止める（黙って減らさない）
        uvs.setdefault(selector, []).append((codepoint, alternates[cmap[codepoint]]))

    table = CmapSubtable.newSubtable(14)
    table.platformID, table.platEncID, table.language = 0, 5, 0xFF
    table.cmap = {}
    table.uvsDict = uvs
    tables = [t for t in font["cmap"].tables if t.format != 14] + [table]
    font["cmap"].tables = sorted(
        tables, key=lambda t: (t.platformID, t.platEncID, t.language)
    )
    return sum(map(len, uvs.values()))


def main():
    reference, *paths = sys.argv[1:]
    sequences = jp04_sequences(TTFont(reference))
    for path in paths:
        font = TTFont(path, recalcTimestamp=False)
        count = add_sequences(font, sequences)
        font.save(path)
        print(f"{path}: added {count} variation sequences")


if __name__ == "__main__":
    main()
