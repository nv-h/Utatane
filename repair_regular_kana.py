"""YasashisaGothicBold-V2_-30.ttf のかな系を、V2 から作り直す。

-30 は V2 を FontForge の Change Weight（-30）で細くしたもので、画の継ぎ目でトンガリが出たり、
画の一部が欠けたり（ヅの点が1本無いなど）していた。また細くしたときに、V2 の角の丸みが消えていた。
かな系（ひらがな・カタカナ・半角カナと、GSUB の置換でそこから届くグリフ）を、次のように作り直す:
- V2 の字の縁から、どこでもちょうど15単位内側を輪郭にする（白い部分の角は V2 と同じく尖らせる）
- 外側の角を半径 8 で丸める（漢字の Regular と同じ。prepare_mplus_kanji.py）
- V2 には、濁点・半濁点が本体と1つの輪郭につながっている字（げ・ぜ・ば・ぱ・ザ）がある。
  削っただけではつながったまま残るので、作り直す前の -30（commit ORIGINAL_REF のもの。濁点が
  別の輪郭になっている）を手本に、つなぎ目で切り離す（outline_morph.separate_strokes）
輪郭の加工は outline_morph.py で行い、FontForge で曲線に当てはめる（当てはめで形が変わらないかを確かめる）。
かな系はいつも全字を V2 から作り直すので、繰り返し実行しても結果は変わらない。
今の形とはっきり違う字（細い差を除いても差が残る字。壊れていた字など）は一覧に出す。

漢字は M+ 1m から作ったもの（prepare_mplus_kanji.py）を使うので、ここでは扱わない。

リポジトリ直下で、uv 経由で実行する（FontForge を呼ぶ）:
    uv run python repair_regular_kana.py            # 作り直して書き換える
    uv run python repair_regular_kana.py --dry-run  # はっきり変わる字を表示するだけ
"""

import argparse
import subprocess
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont

from outline_morph import (
    check_fit,
    copy_glyph,
    default_fontforge,
    difference,
    fit_curves,
    loops_glyph,
    offset,
    polygons,
    rounded,
    separate_strokes,
    set_glyph,
)

REPO = Path(__file__).resolve().parent
BOLD = REPO / "sourceFonts" / "YasashisaGothicBold-V2.ttf"
REGULAR = REPO / "sourceFonts" / "YasashisaGothicBold-V2_-30.ttf"
DEPTH = 15  # -30 は V2 より片側15単位細い
RADIUS = 8  # 外側の角の丸めの半径
KANA_RANGES = ((0x3041, 0x30FF), (0x31F0, 0x31FF), (0xFF65, 0xFF9F))
ORIGINAL_REF = "f2eda0e"  # 作り直す前の -30 がある commit（どこが別の画かの手本にする）


def kana_family(font):
    """かな系のグリフ名（cmap と、GSUB の置換でそこから届くもの）"""
    names = {
        name
        for cp, name in font.getBestCmap().items()
        if any(lo <= cp <= hi for lo, hi in KANA_RANGES)
    }
    while True:
        added = set()
        for lookup in font["GSUB"].table.LookupList.Lookup:
            for sub in lookup.SubTable:
                sub = getattr(sub, "ExtSubTable", sub)
                for source, target in (getattr(sub, "mapping", None) or {}).items():
                    if source not in names:
                        continue
                    for t in target if isinstance(target, list) else [target]:
                        if isinstance(t, str) and t not in names:
                            added.add(t)
        if not added:
            return names
        names |= added


def original_font(work):
    """作り直す前の -30（ORIGINAL_REF）を git から取り出す"""
    path = work / f"{ORIGINAL_REF}-{REGULAR.name}"
    path.write_bytes(
        subprocess.run(
            ["git", "show", f"{ORIGINAL_REF}:sourceFonts/{REGULAR.name}"],
            cwd=REPO,
            check=True,
            capture_output=True,
        ).stdout
    )
    return TTFont(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fontforge", default=default_fontforge())
    parser.add_argument("--input", type=Path, default=REGULAR)
    parser.add_argument(
        "--output", type=Path, help="書き出す先（既定は --input を上書き）"
    )
    parser.add_argument("--dry-run", action="store_true", help="変わる字を表示するだけ")
    args = parser.parse_args()

    bold = TTFont(BOLD)
    regular = TTFont(args.input)
    bold_set, regular_set = bold.getGlyphSet(), regular.getGlyphSet()
    reverse = {}
    for cp, name in regular.getBestCmap().items():
        reverse.setdefault(name, cp)

    original_set = original_font(REPO / "tmp").getGlyphSet()

    def label(name):
        cp = reverse.get(name)
        return chr(cp) if cp else name

    targets = {}
    separated = []
    for name in sorted(kana_family(regular)):
        if regular["glyf"][name].numberOfContours <= 0:
            continue
        loops = offset(polygons(bold_set, name), DEPTH, sharp_inner=True)
        if name in original_set:
            loops, count = separate_strokes(loops, polygons(original_set, name))
            if count:
                separated.append(label(name))
        loops = rounded(loops, RADIUS)
        targets[name] = loops
        extra, missing = difference(polygons(regular_set, name), loops)
        if extra or missing:
            print(f"{label(name)}\t今にだけ {extra}\t作り直しにだけ {missing}")
    print(f"作り直す字: {len(targets)}（上はそのうち、はっきり変わる字）")
    print(f"濁点などを本体から切り離した字: {' '.join(separated)}")
    if args.dry_run or not targets:
        return

    with tempfile.TemporaryDirectory(dir=REPO / "tmp") as work:
        fitted = fit_curves(regular, targets, work, args.fontforge)
        for name, loops in targets.items():
            if check_fit(fitted, name, loops):
                copy_glyph(fitted, regular, name)
            else:
                # 曲線に当てはめると形が変わる字は、折れ線のまま使う
                print(f"{name}: 折れ線のまま使う")
                set_glyph(regular, name, loops_glyph(loops))
        output = args.output or args.input
        regular.save(output)
    print(f"{output} に書き出した")


if __name__ == "__main__":
    main()
