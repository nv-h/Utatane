"""Utatane の漢字に使う輪郭を、M+ 1m から作る（sourceFonts/mplus-1m-{regular,bold}-kanji.ttf）。

やさしさゴシックボールドV2 の漢字は、M+ の Bold を em の中心付近（x 500, y 380）を基準に約0.976倍し、
外側の角を半径約10で丸めたものになっている（M+ 1m Bold をそうすると、V2 との重なりは約0.98）。
Regular（YasashisaGothicBold-V2_-30.ttf）はそれを Change Weight で細くしたもので、
画の継ぎ目でトンガリや欠けが出ていた。そこで漢字は M+ 1m から次のように作り直す:
- Bold: M+ 1m Bold を同じように縮め、角を半径 10 で丸める（V2 とほぼ同じ形・太さ）
- Regular: M+ 1m Regular を同じように縮め、縁を一様に 3 単位太らせ（今の -30 と同じ太さ）、角を半径 8 で丸める
対象は、やさしさゴシックにあり M+ 1m にもある漢字（CJK 統合漢字・拡張 A・拡張 B・互換漢字）と、
その jp04（JIS2004 字形）の置換先の字形（M+ とやさしさゴシックで同じ150字。GSUB の jp04 を残して書き出す）。

丸めや太らせは outline_morph.py で行い、FontForge で曲線に当てはめる（当てはめで形が変わる字は、
曲線にせず折れ線のまま使う）。
時間がかかる（数十分）ので、生成のたびではなく、ソースが変わったときに実行して結果をコミットする。

リポジトリ直下で、uv 経由で実行する:
    uv run python prepare_mplus_kanji.py
    uv run python prepare_mplus_kanji.py --weight Regular --limit 50 --output-dir tmp/kanji  # 一部だけ試す
    uv run python prepare_mplus_kanji.py --add-missing  # 書き出し済みのものに無い字だけを作って足す
    uv run python prepare_mplus_kanji.py --recheck  # 書き出し済みのものを確かめ直し、だめな字を折れ線にする
"""

import argparse
import tempfile
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from fontTools import subset
from fontTools.ttLib import TTFont

from outline_morph import (
    check_fit,
    copy_glyph,
    default_fontforge,
    fit_curves,
    loops_glyph,
    polygons,
    rounded,
    set_glyph,
)

REPO = Path(__file__).resolve().parent
SOURCE = REPO / "sourceFonts"
YASASHISA = SOURCE / "YasashisaGothicBold-V2.ttf"
SCALE = 0.976
CENTER = np.array([500.0, 380.0])
KANJI_RANGES = (
    (0x4E00, 0x9FCF),
    (0x3400, 0x4DBF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2A6DF),
)
WEIGHTS = {
    # 太さ: 元のフォント, 太らせる量, 角の丸めの半径, 書き出す先
    "Regular": ("mplus-1m-regular.ttf", 3.0, 8.0, "mplus-1m-regular-kanji.ttf"),
    "Bold": ("mplus-1m-bold.ttf", 0.0, 10.0, "mplus-1m-bold-kanji.ttf"),
}


def jp04_alternates(font):
    """jp04 の置換: {置換前のグリフ名: 置換先のグリフ名}"""
    out = {}
    if "GSUB" not in font:
        return out
    table = font["GSUB"].table
    for record in table.FeatureList.FeatureRecord:
        if record.FeatureTag != "jp04":
            continue
        for index in record.Feature.LookupListIndex:
            for sub in table.LookupList.Lookup[index].SubTable:
                sub = getattr(sub, "ExtSubTable", sub)
                out.update(getattr(sub, "mapping", None) or {})
    return out


def init(path, grow, radius):
    global GLYPHS, GROW, RADIUS
    GLYPHS, GROW, RADIUS = TTFont(path).getGlyphSet(), grow, radius


def outline(name):
    polys = [(q - CENTER) * SCALE + CENTER for q in polygons(GLYPHS, name)]
    return name, rounded(polys, RADIUS, GROW)


def init_check(path):
    global FITTED
    FITTED = TTFont(path)


def check(item):
    name, loops = item
    return name, check_fit(FITTED, name, loops)


def fallback(font, outlines, fitted, results, weight):
    """当てはめで形が変わる字は、曲線にせず折れ線のまま使う（形は正確で、点が多いだけ）"""
    bad = sorted(name for name, ok in results.items() if not ok)
    for name in outlines:
        if name in bad:
            set_glyph(font, name, loops_glyph(outlines[name]))
        elif fitted is not font:
            copy_glyph(fitted, font, name)
    if bad:
        print(f"{weight}: 折れ線のまま使う字: {' '.join(bad)}", flush=True)


def check_all(fitted_path, outlines, jobs):
    with Pool(jobs, initializer=init_check, initargs=(fitted_path,)) as pool:
        return dict(pool.imap_unordered(check, outlines.items(), chunksize=8))


def build(weight, limit, fontforge, jobs, output_dir, recheck, add_missing):
    source, grow, radius, target = WEIGHTS[weight]
    mplus = TTFont(SOURCE / source)
    have = mplus.getBestCmap()
    cps = [
        cp
        for cp in sorted(TTFont(YASASHISA).getBestCmap())
        if any(lo <= cp <= hi for lo, hi in KANJI_RANGES) and cp in have
    ]
    if limit:
        cps = cps[:limit]
    options = subset.Options()
    options.layout_features = ["jp04"]
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.glyph_names = True
    options.notdef_outline = True
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=cps)
    subsetter.subset(mplus)
    # M+ の post にはグリフ名が無く（format 3）、名前は読み込むときに番号から作られる。
    # 切り出すと番号がずれ、jp04 の字形（glyph07781 など）の名前が変わるので、名前を書き込む
    mplus["post"].formatType = 2.0
    mplus["post"].extraNames = []
    mplus["post"].mapping = {}
    names = [have[cp] for cp in cps]
    alternates = sorted(set(jp04_alternates(mplus).values()))
    names += alternates
    if add_missing:
        # 書き出し済みの字はそのまま写し、無い字だけを加工する。グリフ名は M+ の番号から
        # 付くので、対象の字が増えても変わらない
        done = TTFont(output_dir / target)
        ready = set(done.getGlyphOrder())
        for name in names:
            if name in ready:
                copy_glyph(done, mplus, name)
        names = [name for name in names if name not in ready]
        alternates = [name for name in alternates if name not in ready]
        if not names:
            print(f"{weight}: 足りない字はありません", flush=True)
            return
    print(
        f"{weight}: {len(names)} 字（うち jp04 の字形 {len(alternates)}）を加工中 …",
        flush=True,
    )

    start = time.time()
    with Pool(jobs, initializer=init, initargs=(SOURCE / source, grow, radius)) as pool:
        outlines = dict(pool.imap_unordered(outline, names, chunksize=8))
    print(f"{weight}: 加工 {time.time() - start:.0f} 秒", flush=True)

    if recheck:
        # 書き出し済みのもの（当てはめた結果）を確かめ直す。当てはめは毎回同じ結果になるので、
        # 作り直したときと同じものになる
        done = TTFont(output_dir / target)
        fallback(
            done, outlines, done, check_all(output_dir / target, outlines, jobs), weight
        )
        done.save(output_dir / target)
    else:
        with tempfile.TemporaryDirectory(dir=REPO / "tmp") as work:
            fitted = fit_curves(mplus, outlines, work, fontforge)
            results = check_all(Path(work) / "fit.ttf", outlines, jobs)
            fallback(mplus, outlines, fitted, results, weight)
        mplus.save(output_dir / target)
    print(
        f"{weight}: {output_dir / target}（{time.time() - start:.0f} 秒）", flush=True
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--weight", choices=list(WEIGHTS), action="append")
    parser.add_argument("--limit", type=int, help="先頭からこの字数だけ作る（試す用）")
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--fontforge", default=default_fontforge())
    parser.add_argument("--output-dir", type=Path, default=SOURCE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--add-missing",
        action="store_true",
        help="書き出し済みのものに無い字だけを作って足す（対象の範囲を広げたとき）",
    )
    mode.add_argument(
        "--recheck",
        action="store_true",
        help="当てはめ直さず、書き出し済みのものを確かめ直して、だめな字を折れ線にする",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for weight in args.weight or list(WEIGHTS):
        build(
            weight,
            args.limit,
            args.fontforge,
            args.jobs,
            args.output_dir,
            args.recheck,
            args.add_missing,
        )


if __name__ == "__main__":
    main()
