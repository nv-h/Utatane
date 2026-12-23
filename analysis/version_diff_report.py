"""フォントの版どうしの違いを、変更の意味と確認の優先度ごとにまとめた HTML を作る。

並べた版の隣どうし（1→2、2→3 …）を比べ、版の組ごとに次を出す。
  - 変更の意味 × 優先度の表（押すとその変更だけを表示する）
  - フォント全体の値（行の高さ・xAvgCharWidth・字面範囲など）の変化と、その意味
  - 文字ごとの変化（旧・新・重ね合わせの図、変化の量、意図の説明）
  - 文字から届かないグリフ（GSUB の代替字形・使われないグリフ）の増減
  - --ref で git の参照を渡したときは、その間のコミット
  - --notes でリリースノートを渡したときは、その本文

変更の意味は、旧と新の輪郭・送り幅・セルや win の範囲との関係から判定する
（例: win からはみ出していた文字が等倍に縮んで収まった → 「Windows で欠けないよう縮めた」）。
理由を判定できない変化や、悪くなった変化（セルや win からはみ出すようになった、送り幅が方針と
合わなくなった、文字が消えた）は、それぞれ別の分類にして目立たせる。

確認の優先度:
  高 … 退行の疑い。または、よく使う文字（ASCII・Shift_JIS で表せる文字）の見た目・送り幅の変化
  中 … そのほかの入力できる文字の見た目・送り幅の変化、文字の追加
  低 … 見た目の変わらない変更、GSUB の代替字形、使われないグリフ

例（リポジトリ直下で実行する）:
    uv run python analysis/version_diff_report.py \\
        --version v1.2.1=dist/Utatane_v1.2.1 \\
        --version master=tmp/compare/master \\
        --version 今回=dist \\
        --ref v1.2.1=Utatane_v1.2.1 --ref master=master --ref 今回=HEAD \\
        --output tmp/version-diff/version_diff.html
過去の版のフォントは analysis/build_version.py で git の参照から作れる。
GitHub のリリースどうしを比べるときは analysis/release_diff_report.py を使う。
"""

import argparse
import html
import itertools
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from matplotlib.path import Path as MplPath
from win_clipping_report import gsub_outputs

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from width_policy import expected_cells

WEIGHTS = ("Regular", "Bold")
CSS_WEIGHT = {"Regular": 400, "Bold": 700}
STEP = 12  # 見た目の比較に使う格子の間隔（1000 UPM の単位。16px 表示の約 1/5px）
SAME_BOX = 2  # 範囲の差がこれ以下なら同じ範囲とみなす
INVISIBLE = 0.02  # 塗りの差（格子の点の割合）がこれ未満なら見た目は同じとみなす
EXPLAINED = 0.05  # 移動・拡大縮小で説明できるとみなす塗りの差
MAX_CARDS = 150  # 分類ごと・ウェイトごとに図を出す最大数（残りは文字だけ並べる）
DEGENERATE_SIZE = 2
BLANK_CATEGORIES = {
    "Zs",
    "Zl",
    "Zp",
    "Cc",
    "Cf",
}  # 輪郭が無いのが正しい文字（空白・制御文字）


# ---------------------------------------------------------------- 輪郭


class FlattenPen(BasePen):
    """輪郭を折れ線（多角形）の並びにする"""

    def __init__(self, glyph_set, steps=6):
        super().__init__(glyph_set)
        self.steps = steps
        self.polygons = []
        self.current = []

    def _moveTo(self, p):
        self.current = [p]

    def _lineTo(self, p):
        self.current.append(p)

    def _qCurveToOne(self, p1, p2):
        p0 = self._getCurrentPoint()
        for i in range(1, self.steps + 1):
            t = i / self.steps
            u = 1 - t
            self.current.append(
                (
                    u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
                )
            )

    def _curveToOne(self, p1, p2, p3):
        p0 = self._getCurrentPoint()
        for i in range(1, self.steps + 1):
            t = i / self.steps
            u = 1 - t
            a, b, c, d = u**3, 3 * u * u * t, 3 * u * t * t, t**3
            self.current.append(
                (
                    a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1],
                )
            )

    def _closePath(self):
        if self.current:
            self.polygons.append(np.array(self.current, dtype=float))
        self.current = []

    _endPath = _closePath


def is_degenerate(poly):
    if len(np.unique(poly, axis=0)) <= 2:
        return True
    size = poly.max(axis=0) - poly.min(axis=0)
    return size.max() <= DEGENERATE_SIZE


@dataclass
class Glyph:
    name: str
    advance: int
    polygons: list
    bounds: tuple | None
    signature: bytes
    svg: str = ""

    @property
    def empty(self):
        return self.bounds is None


def load_glyph(font, glyph_set, name):
    pen = FlattenPen(glyph_set)
    glyph_set[name].draw(pen)
    polygons = [p for p in pen.polygons if not is_degenerate(p)]
    if polygons:
        stacked = np.concatenate(polygons)
        x0, y0 = stacked.min(axis=0)
        x1, y1 = stacked.max(axis=0)
        bounds = (float(x0), float(y0), float(x1), float(y1))
    else:
        bounds = None
    signature = b"|".join(np.round(p, 1).tobytes() for p in polygons)
    return Glyph(name, font["hmtx"][name][0], polygons, bounds, signature)


def svg_path(glyph_set, name):
    recording = DecomposingRecordingPen(glyph_set)
    glyph_set[name].draw(recording)
    pen = SVGPathPen(glyph_set)
    contour = []
    for operator, operands in recording.value:
        contour.append((operator, operands))
        if operator in ("closePath", "endPath"):
            if (
                sum(len(a) for op, a in contour if op not in ("closePath", "endPath"))
                > 2
            ):
                for op, args in contour:
                    getattr(pen, op)(*args)
            contour = []
    return pen.getCommands()


def raster(polygons, origin, shape, transform=None):
    """格子の点が塗られるか（非ゼロ規則）"""
    x0, y0 = origin
    ny, nx = shape
    xs = x0 + (np.arange(nx) + 0.5) * STEP
    ys = y0 + (np.arange(ny) + 0.5) * STEP
    grid_x, grid_y = np.meshgrid(xs, ys)
    points = np.column_stack([grid_x.ravel(), grid_y.ravel()])
    winding = np.zeros(len(points), dtype=int)
    for poly in polygons:
        if transform is not None:
            sx, sy, tx, ty = transform
            poly = poly * (sx, sy) + (tx, ty)
        x = poly[:, 0]
        y = poly[:, 1]
        area = np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))
        if area == 0:
            continue
        lo, hi = poly.min(axis=0), poly.max(axis=0)
        near = np.all((points >= lo) & (points <= hi), axis=1)
        if not near.any():
            continue
        inside = MplPath(poly).contains_points(points[near])
        winding[np.flatnonzero(near)[inside]] += 1 if area > 0 else -1
    return winding != 0


def exact_transform(old, new):
    """点の並びが同じなら、移動・拡大縮小（sx, sy, tx, ty）を直接求める。当てはまらなければ None"""
    if len(old.polygons) != len(new.polygons) or any(
        len(p) != len(q) for p, q in zip(old.polygons, new.polygons)
    ):
        return None
    p = np.concatenate(old.polygons)
    q = np.concatenate(new.polygons)
    result = []
    for axis in (0, 1):
        x, y = p[:, axis], q[:, axis]
        spread = x.max() - x.min()
        if spread < 1:
            scale, offset = 1.0, float(np.mean(y - x))
        else:
            scale, offset = np.polyfit(x, y, 1)
        if np.abs(scale * x + offset - y).max() > 1.5:
            return None
        result.append((float(scale), float(offset)))
    (sx, tx), (sy, ty) = result
    return sx, sy, tx, ty


def compare_shapes(old, new):
    """見た目の差を調べる。(塗りの差の割合, 移動・拡大縮小の当てはめ, 当てはめた後の差の割合)"""
    ox0, oy0, ox1, oy1 = old.bounds
    nx0, ny0, nx1, ny1 = new.bounds
    lo_x, lo_y = min(ox0, nx0) - STEP, min(oy0, ny0) - STEP
    hi_x, hi_y = max(ox1, nx1) + STEP, max(oy1, ny1) + STEP
    shape = (int((hi_y - lo_y) // STEP) + 1, int((hi_x - lo_x) // STEP) + 1)
    origin = (lo_x, lo_y)
    a = raster(old.polygons, origin, shape)
    b = raster(new.polygons, origin, shape)
    ink = max(a.sum(), b.sum(), 1)
    diff = (a ^ b).sum() / ink

    ow, oh, nw, nh = ox1 - ox0, oy1 - oy0, nx1 - nx0, ny1 - ny0
    sx = nw / ow if ow > 0 else 1.0
    sy = nh / oh if oh > 0 else 1.0
    transform = (sx, sy, nx0 - ox0 * sx, ny0 - oy0 * sy)
    fitted = raster(old.polygons, origin, shape, transform)
    fitted_diff = (fitted ^ b).sum() / ink
    return diff, transform, fitted_diff


# ---------------------------------------------------------------- 版の読み込み


@dataclass
class Build:
    label: str
    weight: str
    path: Path
    font: TTFont = field(repr=False)
    cmap: dict = field(repr=False)
    win: tuple = (800, 200)

    @classmethod
    def open(cls, label, directory, weight):
        path = Path(directory) / f"Utatane-{weight}.ttf"
        font = TTFont(path)
        os2 = font["OS/2"]
        return cls(
            label,
            weight,
            path,
            font,
            font.getBestCmap(),
            (os2.usWinAscent, os2.usWinDescent),
        )


def mplus_cells():
    font = TTFont(REPO / "sourceFonts" / "mplus-1m-regular.ttf")
    half = font["head"].unitsPerEm // 2
    metrics = font["hmtx"].metrics
    return {
        cp: metrics[g][0] // half
        for cp, g in font.getBestCmap().items()
        if metrics[g][0] in (half, 2 * half)
    }


def is_common(cp):
    """よく使う文字: ASCII と、Shift_JIS（cp932）で表せる文字"""
    if 0x20 <= cp <= 0x7E:
        return True
    try:
        chr(cp).encode("cp932")
    except UnicodeEncodeError:
        return False
    return True


# ---------------------------------------------------------------- 変更の意味


@dataclass
class Category:
    key: str
    label: str
    meaning: str
    tone: str  # bad / fix / info / quiet


CATEGORIES = [
    Category(
        "removed",
        "文字の削除",
        "前の版では入力できた文字が、cmap から無くなった。その文字は別のフォントで代わりに表示される。"
        "意図した削除でなければ退行。",
        "bad",
    ),
    Category(
        "removed_blank",
        "輪郭の無い文字を外した",
        "前の版では cmap にあったが輪郭が無く、何も描かれなかった文字（空白類を除く）が、cmap から無くなった。"
        "空白で表示されていたものが、別のフォントで代わりに表示されるようになる。",
        "fix",
    ),
    Category(
        "regress_win",
        "退行の疑い: win の範囲からはみ出すようになった",
        "輪郭が usWinAscent / usWinDescent の外に出るようになった。Windows の GDI では、はみ出した部分が欠けて表示される。",
        "bad",
    ),
    Category(
        "regress_cell",
        "退行の疑い: セルからはみ出すようになった",
        "輪郭が送り幅のセル（0〜幅）の外に出るようになった。等幅の表示で隣の文字に重なる。",
        "bad",
    ),
    Category(
        "regress_advance",
        "退行の疑い: 送り幅が方針と合わなくなった",
        "送り幅が変わり、width_policy.expected_cells() の方針（東アジアの幅・M+ の幅）と合わなくなった。"
        "端末などで桁がずれる。",
        "bad",
    ),
    Category(
        "advance",
        "送り幅を方針に合わせた",
        "送り幅（半角 500 / 全角 1000 / 結合記号 0）が、width_policy.expected_cells() の方針に合うよう変わった。"
        "端末やエディターで、文字が想定どおりの桁数を占めるようにするため（apply_width_policy()）。",
        "fix",
    ),
    Category(
        "advance_other",
        "送り幅の変更（方針の無い文字）",
        "方針の決まっていない文字（東アジアの幅が A で M+ に無い記号など）の送り幅が変わった。"
        "意図どおりか確認する。",
        "info",
    ),
    Category(
        "win_fit",
        "Windows で欠けないよう縮めた",
        "win の範囲（usWinAscent / usWinDescent）からはみ出していた輪郭を、等倍に縮めて範囲の内側に収めた。"
        "Windows の GDI は win の外側を描かないため（fit_within_win_metrics()）。行の高さは変えていない。",
        "fix",
    ),
    Category(
        "cell_fit",
        "セルからのはみ出しを直した",
        "送り幅のセルからはみ出していた輪郭を、移動または横に縮めてセルの内側に収めた。"
        "隣の文字に重ならないようにするため（improved_width_adjustment() の修正・apply_width_policy() の収め直し）。",
        "fix",
    ),
    Category(
        "move",
        "位置の移動（理由は判定できない）",
        "形と大きさは同じまま、位置だけが変わった。セルや win の範囲との関係は前と同じなので、意図を確認する。",
        "info",
    ),
    Category(
        "scale",
        "大きさの変更（理由は判定できない）",
        "形は同じまま、拡大・縮小された。セルや win の範囲との関係は前と同じなので、意図を確認する。",
        "info",
    ),
    Category(
        "reshape",
        "字形の変更",
        "移動や拡大縮小では説明できない形の変化。元にするフォントの差し替え（M+ の字形を使うなど）や、"
        "記号の付け方の変更などで起きる。",
        "info",
    ),
    Category(
        "added",
        "文字の追加",
        "前の版には無かった文字が、入力できるようになった。",
        "info",
    ),
    Category(
        "invisible",
        "見た目の変わらない変更",
        "点の数や並び（2次曲線への変換・迷子の点の除去など）は変わったが、描画される形・位置・送り幅は同じ。",
        "quiet",
    ),
]
CATEGORY = {c.key: c for c in CATEGORIES}
PRIORITIES = {"high": "高", "mid": "中", "low": "低"}


@dataclass
class Change:
    weight: str
    cp: int
    category: str
    priority: str
    detail: str
    old: Glyph | None
    new: Glyph | None
    old_win: tuple
    new_win: tuple
    pattern: str = ""


def out_of_cell(glyph, margin=1):
    if glyph is None or glyph.empty or glyph.advance == 0:
        return 0
    x0, _, x1, _ = glyph.bounds
    over = max(-x0, x1 - glyph.advance)
    return over if over > margin else 0


def out_of_win(glyph, win):
    if glyph is None or glyph.empty:
        return 0
    _, y0, _, y1 = glyph.bounds
    over = max(y1 - win[0], -win[1] - y0)
    return max(0, over)


def describe_transform(transform):
    sx, sy, _, _ = transform
    parts = []
    if abs(sx - 1) > 0.01 or abs(sy - 1) > 0.01:
        if abs(sx - sy) <= 0.01:
            parts.append(f"等倍に {sx:.0%}")
        else:
            parts.append(f"横 {sx:.0%}・縦 {sy:.0%}")
    return parts


def rounded(value, step):
    return int(round(value / step) * step)


def pattern_of(old, new, transform, visible, dx, dy):
    """似た変化をまとめるための見出し（送り幅・移動量・縮小率を丸めたもの）"""
    parts = []
    if old.advance != new.advance:
        parts.append(f"送り幅 {old.advance}→{new.advance}")
    if not visible:
        parts.append("見た目は同じ")
    elif transform is None:
        parts.append("形の変化")
    else:
        sx, sy, _, _ = transform
        if abs(sx - 1) > 0.01 or abs(sy - 1) > 0.01:
            if abs(sx - sy) <= 0.01:
                parts.append(f"等倍に約{rounded(sx * 100, 5)}%")
            else:
                if abs(sx - 1) > 0.01:
                    parts.append(f"横に約{rounded(sx * 100, 5)}%")
                if abs(sy - 1) > 0.01:
                    parts.append(f"縦に約{rounded(sy * 100, 5)}%")
        for amount, minus, plus in ((dx, "左", "右"), (dy, "下", "上")):
            if abs(amount) > SAME_BOX:
                step = 5 if abs(amount) < 100 else 25
                parts.append(
                    f"{minus if amount < 0 else plus}へ約{abs(rounded(amount, step)) or step}"
                )
    return "・".join(parts)


def classify(weight, cp, old, new, old_win, new_win, cells):
    """1文字の変化を分類する。変化が無ければ None"""
    common = is_common(cp)
    visible_priority = "high" if common else "mid"
    if old is None:
        return Change(
            weight,
            cp,
            "added",
            "mid",
            "新しく入力できるようになった",
            None,
            new,
            old_win,
            new_win,
            "追加",
        )
    if new is None:
        if old.empty and unicodedata.category(chr(cp)) not in BLANK_CATEGORIES:
            return Change(
                weight,
                cp,
                "removed_blank",
                "low",
                "輪郭の無いグリフだったものが cmap から無くなった",
                old,
                None,
                old_win,
                new_win,
                "輪郭の無い文字の削除",
            )
        return Change(
            weight,
            cp,
            "removed",
            "high",
            "cmap から無くなった",
            old,
            None,
            old_win,
            new_win,
            "削除",
        )

    same_outline = old.signature == new.signature
    if same_outline and old.advance == new.advance:
        return None

    notes = []
    if old.advance != new.advance:
        notes.append(f"送り幅 {old.advance} → {new.advance}")

    # 見た目の変化
    visible = False
    transform = None
    if old.empty != new.empty:
        visible = True
        notes.append("輪郭が無くなった" if new.empty else "輪郭が付いた")
    elif not old.empty and not same_outline:
        same_box = all(abs(a - b) <= SAME_BOX for a, b in zip(old.bounds, new.bounds))
        exact = exact_transform(old, new)
        if exact is not None:
            # 点の並びが同じ: 移動・拡大縮小だけ。範囲がほぼ同じなら見た目は同じ
            if not same_box:
                visible = True
                transform = exact
        else:
            diff, fit, fitted_diff = compare_shapes(old, new)
            if not (same_box and diff < INVISIBLE):
                visible = True
                if fitted_diff < EXPLAINED:
                    transform = fit
                notes.append(f"塗りの差 {diff:.0%}")

    old_cell, new_cell = out_of_cell(old), out_of_cell(new)
    old_out, new_out = out_of_win(old, old_win), out_of_win(new, new_win)
    if old_cell or new_cell:
        notes.append(f"セルからのはみ出し {old_cell:.0f} → {new_cell:.0f}")
    if old_out or new_out:
        notes.append(f"win からのはみ出し {old_out:.0f} → {new_out:.0f}")
    dx = dy = 0
    if transform:
        notes.extend(describe_transform(transform))
        ox0, oy0, ox1, oy1 = old.bounds
        nx0, ny0, nx1, ny1 = new.bounds
        # 横の移動はセルの中央からの位置で測る（送り幅が変わった分は数えない）
        dx = (nx0 + nx1 - new.advance - ox0 - ox1 + old.advance) / 2
        dy = (ny0 + ny1 - oy0 - oy1) / 2
        if abs(dx) > SAME_BOX or abs(dy) > SAME_BOX:
            notes.append(f"セル中央に対する移動 ({dx:+.0f}, {dy:+.0f})")
    detail = "、".join(notes)
    pattern = pattern_of(old, new, transform, visible, dx, dy)

    def change(category, priority):
        return Change(
            weight, cp, category, priority, detail, old, new, old_win, new_win, pattern
        )

    # 悪くなった変化を先に見る
    if new_out > old_out + SAME_BOX and visible:
        return change("regress_win", "high")
    if new_cell > old_cell + SAME_BOX and (visible or old.advance != new.advance):
        return change("regress_cell", "high")
    if old.advance != new.advance:
        policy = expected_cells(cp, cells)
        if policy is not None and new.advance != policy * 500:
            return change("regress_advance", "high")
        return change(
            "advance" if policy is not None else "advance_other", visible_priority
        )
    if not visible:
        return change("invisible", "low")
    if old_out and new_out < old_out:
        return change("win_fit", visible_priority)
    if old_cell and new_cell < old_cell:
        return change("cell_fit", visible_priority)
    if transform:
        sx, sy, _, _ = transform
        moved_only = abs(sx - 1) <= 0.01 and abs(sy - 1) <= 0.01
        return change("move" if moved_only else "scale", visible_priority)
    return change("reshape", visible_priority)


def compare_builds(old_build, new_build, cells):
    old_set, new_set = old_build.font.getGlyphSet(), new_build.font.getGlyphSet()
    cache_old, cache_new = {}, {}

    def get(build, glyph_set, cache, name):
        if name not in cache:
            cache[name] = load_glyph(build.font, glyph_set, name)
        return cache[name]

    changes = []
    for cp in sorted(old_build.cmap.keys() | new_build.cmap.keys()):
        old_name, new_name = old_build.cmap.get(cp), new_build.cmap.get(cp)
        old = get(old_build, old_set, cache_old, old_name) if old_name else None
        new = get(new_build, new_set, cache_new, new_name) if new_name else None
        found = classify(
            old_build.weight, cp, old, new, old_build.win, new_build.win, cells
        )
        if found:
            for glyph, glyph_set in ((found.old, old_set), (found.new, new_set)):
                if glyph is not None and not glyph.svg:
                    glyph.svg = svg_path(glyph_set, glyph.name)
            changes.append(found)
    return changes


def unencoded_summary(old_build, new_build):
    """cmap から届かないグリフの増減と変化"""

    def reach(build):
        encoded = set(build.cmap.values())
        produced = gsub_outputs(build.font)
        kinds = {}
        for name in build.font.getGlyphOrder():
            if name in encoded:
                continue
            kinds[name] = "gsub" if name in produced else "unused"
        return kinds, produced

    old_kinds, old_produced = reach(old_build)
    new_kinds, _ = reach(new_build)
    counts = Counter()
    for name, kind in old_kinds.items():
        if name not in new_build.font.getGlyphOrder():
            counts[("removed", kind)] += 1
    new_order = set(old_build.font.getGlyphOrder())
    for name, kind in new_kinds.items():
        if name not in new_order:
            counts[("added", kind)] += 1

    old_set, new_set = old_build.font.getGlyphSet(), new_build.font.getGlyphSet()
    changed = []
    for name, kind in old_kinds.items():
        if kind != "gsub" or new_kinds.get(name) != "gsub":
            continue
        old = load_glyph(old_build.font, old_set, name)
        new = load_glyph(new_build.font, new_set, name)
        if old.signature == new.signature and old.advance == new.advance:
            continue
        if old.empty or new.empty:
            continue
        same_box = all(abs(a - b) <= SAME_BOX for a, b in zip(old.bounds, new.bounds))
        if same_box and old.advance == new.advance:
            continue
        old.svg = svg_path(old_set, name)
        new.svg = svg_path(new_set, name)
        changed.append((name, sorted(old_produced.get(name, ())), old, new))
    counts[("changed", "gsub")] = len(changed)
    return counts, changed


# ---------------------------------------------------------------- フォント全体の値


def instructed(font):
    glyf = font["glyf"]
    return sum(
        1
        for name in font.getGlyphOrder()
        if glyf[name].numberOfContours
        and getattr(glyf[name], "program", None) is not None
        and len(glyf[name].program.getBytecode()) > 0
    )


def features(font, tag):
    if tag not in font:
        return "なし"
    records = font[tag].table.FeatureList.FeatureRecord
    return " ".join(sorted({r.FeatureTag for r in records})) or "なし"


FONT_VALUES = [
    # (名前, 値を取る関数, 変わったときの意味, 変わったときの優先度)
    (
        "版の文字列（name ID 5）",
        lambda b: b.font["name"].getDebugName(5),
        "フォントの版。配布する版では上げておく。",
        "low",
    ),
    (
        "ファイルサイズ",
        lambda b: f"{b.path.stat().st_size / 1_000_000:.2f}MB",
        "グリフ・輪郭の点・ヒンティング命令の増減で変わる。",
        "low",
    ),
    (
        "グリフ数",
        lambda b: f"{len(b.font.getGlyphOrder()):,}",
        "使われないグリフの除去や、文字の追加・削除で変わる。",
        "low",
    ),
    (
        "入力できる文字の数（cmap）",
        lambda b: f"{len(b.cmap):,}",
        "減ったときは、表示できなくなった文字がある。",
        "high",
    ),
    (
        "usWinAscent / usWinDescent",
        lambda b: f"{b.win[0]} / {b.win[1]}",
        "Windows（GDI）の行の高さと、描画される上下の範囲。変わると行間と欠け方が変わる。",
        "high",
    ),
    (
        "hhea の ascender / descender / lineGap",
        lambda b: "{} / {} / {}".format(
            b.font["hhea"].ascent, b.font["hhea"].descent, b.font["hhea"].lineGap
        ),
        "macOS や多くのアプリの行の高さ。変わると行間が変わる。",
        "high",
    ),
    (
        "OS/2 の sTypoAscender / sTypoDescender / sTypoLineGap",
        lambda b: "{} / {} / {}".format(
            b.font["OS/2"].sTypoAscender,
            b.font["OS/2"].sTypoDescender,
            b.font["OS/2"].sTypoLineGap,
        ),
        "USE_TYPO_METRICS を見るアプリの行の高さ。",
        "high",
    ),
    (
        "xAvgCharWidth",
        lambda b: str(b.font["OS/2"].xAvgCharWidth),
        "Windows の GDI は、日本語フォントでこれが半角幅（500）でないと、2バイト文字をこの2倍の幅で送る。",
        "high",
    ),
    (
        "head の xMin 〜 xMax（幅）",
        lambda b: "{} 〜 {}（{}）".format(
            b.font["head"].xMin,
            b.font["head"].xMax,
            b.font["head"].xMax - b.font["head"].xMin,
        ),
        "字面全体の範囲。GDI の tmMaxCharWidth（最大文字幅）になり、大きすぎるとアプリが文字の幅を見誤る。",
        "mid",
    ),
    (
        "head の yMin 〜 yMax",
        lambda b: f"{b.font['head'].yMin} 〜 {b.font['head'].yMax}",
        "字面全体の上下の範囲。",
        "low",
    ),
    (
        "下線の位置 / 太さ（post）",
        lambda b: "{} / {}".format(
            b.font["post"].underlinePosition, b.font["post"].underlineThickness
        ),
        "下線を引く位置。変わると下線と文字の間隔が変わる。",
        "mid",
    ),
    (
        "ヒンティング命令のあるグリフ",
        lambda b: f"{instructed(b.font):,}",
        "命令があると、小さいサイズでの描画（特に GDI）が変わる。",
        "mid",
    ),
    (
        "GSUB の機能",
        lambda b: features(b.font, "GSUB"),
        "字形の置換（縦書き・異体字など）。",
        "mid",
    ),
    (
        "GPOS の機能",
        lambda b: features(b.font, "GPOS"),
        "記号の位置合わせ（結合記号を文字の上に付けるなど）。",
        "mid",
    ),
]


# ---------------------------------------------------------------- git


def commits(old_ref, new_ref):
    if not old_ref or not new_ref:
        return None
    result = subprocess.run(
        [
            "git",
            "log",
            "--no-merges",
            "--format=%h%x1f%ad%x1f%s%x1f%b%x1e",
            "--date=short",
            f"{old_ref}..{new_ref}",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        return None
    entries = []
    for record in result.stdout.split("\x1e"):
        record = record.strip()
        if not record:
            continue
        sha, date, subject, body = (record.split("\x1f") + [""] * 4)[:4]
        body = "\n".join(
            line
            for line in body.strip().splitlines()
            if not line.startswith("Co-Authored-By")
        ).strip()
        entries.append((sha, date, subject, body))
    return entries


# ---------------------------------------------------------------- HTML


def char_label(cp):
    character = chr(cp)
    name = unicodedata.name(character, "")
    return character, f"U+{cp:04X}", name


def glyph_svg(ids, old, new, old_win, new_win, cp):
    """旧・新・重ね合わせの3つの図。輪郭は defs に1度だけ置いて使い回す"""
    boxes = [g.bounds for g in (old, new) if g is not None and not g.empty]
    advances = [g.advance for g in (old, new) if g is not None]
    left = min([0] + [b[0] for b in boxes]) - 60
    right = max(advances + [b[2] for b in boxes] + [500]) + 60
    top = max([max(old_win[0], new_win[0])] + [b[3] for b in boxes]) + 60
    bottom = max([max(old_win[1], new_win[1])] + [-b[1] for b in boxes]) + 60
    width, height = right - left, top + bottom
    view = f'viewBox="{left:.0f} {-top:.0f} {width:.0f} {height:.0f}"'
    size = f'width="{width * 0.09:.0f}" height="{height * 0.09:.0f}"'
    defs = []
    old_id = new_id = None
    if old is not None and old.svg:
        old_id = f"o{ids}"
        defs.append(f'<path id="{old_id}" d="{old.svg}" transform="scale(1,-1)"/>')
    if new is not None and new.svg:
        new_id = f"n{ids}"
        defs.append(f'<path id="{new_id}" d="{new.svg}" transform="scale(1,-1)"/>')

    def frame(glyph, win):
        parts = [
            f'<line class="win" x1="{left}" x2="{right}" y1="{-win[0]}" y2="{-win[0]}"/>',
            f'<line class="win" x1="{left}" x2="{right}" y1="{win[1]}" y2="{win[1]}"/>',
            f'<line class="base" x1="{left}" x2="{right}" y1="0" y2="0"/>',
        ]
        if glyph is not None:
            parts.insert(
                0,
                f'<rect class="cell" x="0" y="{-win[0]}" width="{glyph.advance}" height="{win[0] + win[1]}"/>',
            )
        return "".join(parts)

    panels = []
    label = chr(cp)
    first = True
    for title, glyph, win, body in (
        (
            "旧",
            old,
            old_win,
            f'<use class="old-fill" href="#{old_id}"/>' if old_id else "",
        ),
        (
            "新",
            new,
            new_win,
            f'<use class="new-fill" href="#{new_id}"/>' if new_id else "",
        ),
        (
            "重ね",
            new or old,
            new_win,
            (f'<use class="new-ghost" href="#{new_id}"/>' if new_id else "")
            + (f'<use class="old-line" href="#{old_id}"/>' if old_id else ""),
        ),
    ):
        extra = f"<defs>{''.join(defs)}</defs>" if first else ""
        first = False
        panels.append(
            f'<figure><svg {view} {size} role="img" aria-label="{html.escape(label)} {title}">'
            f"{extra}{frame(glyph, win)}{body}</svg><figcaption>{title}</figcaption></figure>"
        )
    return "".join(panels)


def pattern_table(weight, items, limit=8, samples=60):
    """似た変化（送り幅・移動量・縮小率が近いもの）ごとの数と文字"""
    by_pattern = defaultdict(list)
    for c in items:
        by_pattern[c.pattern].append(c)
    if len(by_pattern) <= 1 and len(items) <= 3:
        return ""
    rows = []
    ranked = sorted(by_pattern.items(), key=lambda kv: -len(kv[1]))
    for pattern, members in ranked[:limit]:
        priorities = Counter(c.priority for c in members)
        marks = "".join(
            f'<span class="pri p-{p}">{PRIORITIES[p]} {priorities[p]}</span>'
            for p in PRIORITIES
            if priorities[p]
        )
        text = "".join(chr(c.cp) for c in members[:samples])
        more = f" ほか {len(members) - samples} 字" if len(members) > samples else ""
        rows.append(
            f"<tr><th scope='row'>{html.escape(pattern)}</th><td class='num'>{len(members)}</td>"
            f"<td>{marks}</td><td class='chars'>{html.escape(text)}{more}</td></tr>"
        )
    rest = sum(len(m) for _, m in ranked[limit:])
    if rest:
        rows.append(
            f"<tr><th scope='row' class='muted'>ほかのパターン（{len(ranked) - limit} 種）</th>"
            f"<td class='num'>{rest}</td><td></td><td></td></tr>"
        )
    return (
        f'<table class="patterns" data-weight="{CSS_WEIGHT[weight]}"><thead><tr><th>主な変化のパターン</th>'
        f"<th>字数</th><th>優先度</th><th>文字</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def pair_section(
    index, old_label, new_label, results, unencoded, values, log, notes=None
):
    """1組の版の比較"""
    # 表: 変更の意味 × 優先度（ウェイトごと）
    counts = {w: Counter() for w in WEIGHTS}
    for weight, changes in results.items():
        for c in changes:
            counts[weight][(c.category, c.priority)] += 1
    used = [
        c
        for c in CATEGORIES
        if any(counts[w][(c.key, p)] for w in WEIGHTS for p in PRIORITIES)
    ]

    matrix_rows = []
    for category in used:
        cells = []
        for p in PRIORITIES:
            values_html = "".join(
                f'<span data-weight="{CSS_WEIGHT[w]}">{counts[w][(category.key, p)]}</span>'
                for w in WEIGHTS
            )
            has = any(counts[w][(category.key, p)] for w in WEIGHTS)
            cells.append(
                f'<td class="p-{p}">'
                + (
                    f'<button type="button" class="count" data-pick-cat="{category.key}" data-pick-pri="{p}">{values_html}</button>'
                    if has
                    else ""
                )
                + "</td>"
            )
        total = "".join(
            f'<span data-weight="{CSS_WEIGHT[w]}">{sum(counts[w][(category.key, p)] for p in PRIORITIES)}</span>'
            for w in WEIGHTS
        )
        matrix_rows.append(
            f'<tr class="tone-{category.tone}"><th scope="row"><button type="button" class="catname" data-pick-cat="{category.key}" data-pick-pri="all">'
            f"{html.escape(category.label)}</button></th>{''.join(cells)}<td class='total'>{total}</td></tr>"
        )
    matrix = (
        '<table class="matrix"><thead><tr><th>変更の意味</th>'
        + "".join(f'<th class="p-{p}">優先度 {v}</th>' for p, v in PRIORITIES.items())
        + "<th>計</th></tr></thead><tbody>"
        + "".join(matrix_rows)
        + "</tbody></table>"
    )
    if not used:
        matrix = "<p>入力できる文字に変化は無い。</p>"

    # フォント全体の値
    value_rows = []
    for name, (old_values, new_values, meaning, priority) in values.items():
        changed = old_values != new_values
        cls = f' class="changed p-{priority}"' if changed else ""
        mark = (
            f'<span class="pri p-{priority}">{PRIORITIES[priority]}</span>'
            if changed
            else ""
        )
        value_rows.append(
            f"<tr{cls}><th scope='row'>{html.escape(name)}</th>"
            f"<td>{' / '.join(html.escape(v) for v in old_values)}</td>"
            f"<td>{' / '.join(html.escape(v) for v in new_values)}</td>"
            f"<td>{mark}{html.escape(meaning) if changed else ''}</td></tr>"
        )
    values_table = (
        f'<table class="values"><thead><tr><th></th><th>{html.escape(old_label)}<small>Regular / Bold</small></th>'
        f"<th>{html.escape(new_label)}<small>Regular / Bold</small></th><th>変わったときの意味</th></tr></thead>"
        f"<tbody>{''.join(value_rows)}</tbody></table>"
    )

    # 文字ごとの変化
    groups = []
    card_id = 0
    for category in used:
        blocks, patterns = [], []
        for weight in WEIGHTS:
            items = [c for c in results[weight] if c.category == category.key]
            items.sort(key=lambda c: (list(PRIORITIES).index(c.priority), c.cp))
            cards, rest = [], defaultdict(list)
            shown = Counter()
            for c in items:
                if shown[c.priority] >= MAX_CARDS:
                    rest[c.priority].append(c)
                    continue
                shown[c.priority] += 1
                card_id += 1
                character, code, name = char_label(c.cp)
                cards.append(
                    f'<div class="card" data-weight="{CSS_WEIGHT[weight]}" data-cat="{c.category}" data-pri="{c.priority}">'
                    f'<div class="figs">{glyph_svg(f"{index}-{card_id}", c.old, c.new, c.old_win, c.new_win, c.cp)}</div>'
                    f'<div class="meta"><span class="pri p-{c.priority}">{PRIORITIES[c.priority]}</span>'
                    f'<span class="ch">{html.escape(character)}</span> {code}'
                    f"<small>{html.escape(name)}</small><small>{html.escape(c.detail)}</small></div></div>"
                )
            for priority, extra in rest.items():
                text = " ".join(f"{chr(c.cp)}" for c in extra)
                cards.append(
                    f'<div class="rest" data-weight="{CSS_WEIGHT[weight]}" data-cat="{category.key}" data-pri="{priority}">'
                    f'<span class="pri p-{priority}">{PRIORITIES[priority]}</span> ほか {len(extra)} 字（図は省略）: '
                    f'<span class="restchars">{html.escape(text)}</span></div>'
                )
            blocks.append("".join(cards))
            patterns.append(pattern_table(weight, items))
        groups.append(
            f'<section class="group tone-{category.tone}" data-group="{category.key}">'
            f"<h4>{html.escape(category.label)}</h4>"
            f'<p class="meaning">{html.escape(category.meaning)}</p>'
            f"{''.join(patterns)}"
            f'<div class="cards">{"".join(blocks)}</div></section>'
        )

    # cmap から届かないグリフ
    unencoded_rows = []
    labels = {
        ("removed", "unused"): "使われないグリフの削除",
        ("removed", "gsub"): "GSUB の代替字形の削除",
        ("added", "unused"): "使われないグリフの追加",
        ("added", "gsub"): "GSUB の代替字形の追加",
        ("changed", "gsub"): "GSUB の代替字形の位置・大きさ・送り幅の変化",
    }
    for key, label in labels.items():
        values_html = " / ".join(str(unencoded[w][0][key]) for w in WEIGHTS)
        unencoded_rows.append(
            f"<tr><th scope='row'>{label}</th><td>{values_html}</td></tr>"
        )
    alt_cards = []
    for weight in WEIGHTS:
        for name, feats, old, new in unencoded[weight][1][:60]:
            card_id += 1
            alt_cards.append(
                f'<div class="card" data-weight="{CSS_WEIGHT[weight]}">'
                f'<div class="figs">{glyph_svg(f"{index}-{card_id}", old, new, (800, 200), (800, 200), 0x25A1)}</div>'
                f'<div class="meta"><span class="pri p-low">低</span> {html.escape(name)}'
                f"<small>GSUB {html.escape(' '.join(feats))}</small></div></div>"
            )

    log_html = ""
    if log is not None:
        items = "".join(
            f"<li><code>{sha}</code> <span class='date'>{date}</span> <b>{html.escape(subject)}</b>"
            + (
                f"<details><summary>本文</summary><pre>{html.escape(body)}</pre></details>"
                if body
                else ""
            )
            + "</li>"
            for sha, date, subject, body in log
        )
        log_html = (
            f"<h3>この間のコミット（{len(log)} 件）</h3>"
            "<p class='muted'>上の分類は輪郭と送り幅から判定したもの。どのコミットによる変化かは、ここの説明と照らし合わせる。</p>"
            f"<ol class='log'>{items}</ol>"
        )

    notes_html = ""
    if notes:
        notes_html = (
            "<h3>リリースノート</h3>"
            "<p class='muted'>リリースの説明（GitHub）。下の分類と照らし合わせると、変更の意図がわかる。</p>"
            f"<div class='notes'>{html.escape(notes)}</div>"
        )

    return f"""
<section class="pair" data-pair="{index}">
<h2>{html.escape(old_label)} → {html.escape(new_label)}</h2>
{notes_html}
<h3>変更の意味と優先度</h3>
<p class="muted">数字は選んだウェイトの文字数。押すと、下の一覧をその分類・優先度だけに絞る。</p>
{matrix}
<h3>フォント全体の値</h3>
{values_table}
<h3>文字ごとの変化</h3>
<div class="filters"><span>絞り込み:</span> <output class="current">すべて</output>
<button type="button" data-pick-cat="all" data-pick-pri="all">すべて表示</button>
<button type="button" data-pick-cat="all" data-pick-pri="high">優先度 高</button>
<button type="button" data-pick-cat="all" data-pick-pri="mid">優先度 中</button>
<button type="button" data-pick-cat="all" data-pick-pri="low">優先度 低</button></div>
<p class="muted">図の灰色の箱は送り幅のセル、青い線は win の範囲（上 usWinAscent・下 usWinDescent）、点線はベースライン。
「重ね」は新を塗り、旧を赤い線で示す。</p>
{"".join(groups) or "<p>変化は無い。</p>"}
<h3>文字から届かないグリフ</h3>
<table class="values"><thead><tr><th></th><th>Regular / Bold</th></tr></thead><tbody>{"".join(unencoded_rows)}</tbody></table>
<details><summary>GSUB の代替字形で位置・大きさ・送り幅が変わったもの（ウェイトごとに最大 60 個）</summary>
<div class="cards">{"".join(alt_cards)}</div></details>
{log_html}
</section>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--version",
        action="append",
        required=True,
        help="ラベル=フォントのあるディレクトリ（古い順に2つ以上）",
    )
    parser.add_argument(
        "--ref",
        action="append",
        default=[],
        help="ラベル=git の参照（その版のコミット。指定すると間のコミットを出す）",
    )
    parser.add_argument(
        "--notes",
        action="append",
        default=[],
        help="ラベル=テキストファイル（その版のリリースノート。その版への組に出す）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO / "tmp" / "version-diff" / "version_diff.html",
    )
    args = parser.parse_args()
    versions = [tuple(v.split("=", 1)) for v in args.version]
    if len(versions) < 2:
        parser.error("--version を2つ以上指定する")
    refs = dict(tuple(r.split("=", 1)) for r in args.ref)
    notes = {
        label: Path(path).read_text(encoding="utf-8")
        for label, path in (n.split("=", 1) for n in args.notes)
    }
    cells = mplus_cells()

    sections, nav = [], []
    for index, ((old_label, old_dir), (new_label, new_dir)) in enumerate(
        itertools.pairwise(versions)
    ):
        print(f"{old_label} → {new_label}")
        results, unencoded, builds = {}, {}, {}
        for weight in WEIGHTS:
            old_build = Build.open(old_label, old_dir, weight)
            new_build = Build.open(new_label, new_dir, weight)
            builds[weight] = (old_build, new_build)
            results[weight] = compare_builds(old_build, new_build, cells)
            unencoded[weight] = unencoded_summary(old_build, new_build)
            print(f"  {weight}: {len(results[weight])} 字が変化")
        values = {}
        for name, getter, meaning, priority in FONT_VALUES:
            values[name] = (
                [getter(builds[w][0]) for w in WEIGHTS],
                [getter(builds[w][1]) for w in WEIGHTS],
                meaning,
                priority,
            )
        log = commits(refs.get(old_label), refs.get(new_label))
        sections.append(
            pair_section(
                index,
                old_label,
                new_label,
                results,
                unencoded,
                values,
                log,
                notes.get(new_label),
            )
        )
        high = sum(1 for w in WEIGHTS for c in results[w] if c.priority == "high")
        nav.append(
            f'<button type="button" data-show-pair="{index}" aria-pressed="{str(index == 0).lower()}">'
            f"{html.escape(old_label)} → {html.escape(new_label)}<small>優先度 高 {high}</small></button>"
        )

    legend = "".join(
        f"<tr class='tone-{c.tone}'><th scope='row'>{html.escape(c.label)}</th><td>{html.escape(c.meaning)}</td></tr>"
        for c in CATEGORIES
    )
    page = (
        TEMPLATE.replace("{{NAV}}", "".join(nav))
        .replace("{{LEGEND}}", legend)
        .replace("{{SECTIONS}}", "".join(sections))
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(page, encoding="utf-8")
    print(f"HTML: {args.output}")


TEMPLATE = """<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Utatane 版ごとの差分</title>
<style>
:root{color:#192b30;background:#f6f8f7;font:15px/1.55 system-ui,sans-serif;
--high:#c0392b;--mid:#c77c02;--low:#6b7f84;--fix:#12685e;--bad:#c0392b;--info:#2a78d6}
body{width:min(1500px,calc(100% - 32px));margin:20px auto}h1{margin:0;font-size:28px}
h2{font-size:22px;margin:22px 0 4px}h3{font-size:18px;margin:22px 0 6px}h4{font-size:16px;margin:0 0 2px}
p{margin:4px 0 10px;max-width:1100px}small,.muted{color:#52666b;font-size:13px}small{display:block}
table{border-collapse:collapse;background:white}th,td{padding:5px 10px;border-bottom:1px solid #d8e1df;text-align:left;vertical-align:top}
thead{background:#e6efed}
button{font:inherit;padding:3px 10px;border-radius:4px;border:1px solid #afc5bf;background:white;color:inherit;cursor:pointer}
button[aria-pressed=true]{background:#12685e;color:white;border-color:#12685e}
.top{position:sticky;top:0;z-index:3;background:#f6f8f7;padding:6px 0;display:flex;flex-wrap:wrap;gap:6px;align-items:center;border-bottom:1px solid #d8e1df}
.top .sep{width:12px}.top small{display:inline;margin-left:6px;color:inherit;opacity:.8}
table.matrix td{text-align:center;min-width:90px}table.matrix td.total{color:#52666b}
table.matrix button.count{min-width:56px;font-weight:600;font-variant-numeric:tabular-nums}
table.matrix button.catname{border:none;background:none;padding:0;text-align:left;font-weight:600}
th.p-high,.pri.p-high{color:var(--high)}th.p-mid,.pri.p-mid{color:var(--mid)}th.p-low,.pri.p-low{color:var(--low)}
td.p-high button.count{border-color:var(--high);color:var(--high)}td.p-mid button.count{border-color:var(--mid);color:var(--mid)}
.pri{display:inline-block;font-weight:700;font-size:12px;border:1px solid currentColor;border-radius:3px;padding:0 4px;margin-right:6px}
tr.tone-bad th:first-child{border-left:4px solid var(--bad)}tr.tone-fix th:first-child{border-left:4px solid var(--fix)}
tr.tone-info th:first-child{border-left:4px solid var(--info)}tr.tone-quiet th:first-child{border-left:4px solid #c3d2ce}
table.values tr.changed{background:#fff8ec}table.values tr.changed.p-high{background:#fdeeee}
.legend td{max-width:900px}
.filters{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:4px 0}
.filters output{font-weight:600}
section.group{background:white;border:1px solid #d8e1df;border-radius:6px;padding:10px 14px;margin:10px 0}
section.group.tone-bad{border-left:5px solid var(--bad)}section.group.tone-fix{border-left:5px solid var(--fix)}
section.group.tone-info{border-left:5px solid var(--info)}section.group.tone-quiet{border-left:5px solid #c3d2ce}
.meaning{background:#f3f7f6;padding:6px 10px;border-radius:4px;font-size:14px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:8px;margin-top:6px}
.card{border:1px solid #e1e9e7;border-radius:6px;padding:6px 8px;background:white}
.figs{display:flex;gap:6px;align-items:flex-end;overflow-x:auto}
figure{margin:0;text-align:center}figcaption{font-size:11px;color:#52666b}
svg{display:block;overflow:visible}svg .cell{fill:#eef4f2;stroke:#8aa39d;stroke-width:5}
svg .win{stroke:#2a78d6;stroke-width:5;opacity:.6}svg .base{stroke:#afc5bf;stroke-width:4;stroke-dasharray:20 16}
svg .old-fill{fill:#7d8f93}svg .new-fill{fill:#16322e}svg .new-ghost{fill:#16322e;opacity:.35}
svg .old-line{fill:none;stroke:#d03b3b;stroke-width:9}
.meta .ch{font-size:20px;font-weight:600}
table.patterns{margin:6px 0;font-size:14px}table.patterns td.num{text-align:right;font-variant-numeric:tabular-nums}
table.patterns td.chars{font-size:16px;word-break:break-all;max-width:760px}table.patterns .pri{margin-right:4px}
.rest{grid-column:1/-1;font-size:14px;padding:4px 0}.restchars{word-break:break-all;font-size:16px}
ol.log{background:white;border:1px solid #d8e1df;border-radius:6px;padding:8px 8px 8px 40px}
.notes{white-space:pre-wrap;background:white;border:1px solid #d8e1df;border-radius:6px;padding:8px 12px;max-width:1100px;font-size:14px}
ol.log li{margin:3px 0}ol.log .date{color:#52666b;font-size:13px}ol.log pre{white-space:pre-wrap;font-size:13px;margin:4px 0;background:#f3f7f6;padding:6px}
[hidden]{display:none!important}
</style>
<h1>Utatane 版ごとの差分</h1>
<p>版の組ごとに、入力できる文字の輪郭・送り幅の変化を「変更の意味」に分け、確認の優先度を付けて並べる。
変更の意味は、旧と新の輪郭・送り幅・セル（送り幅の範囲）・win の範囲（Windows で描かれる上下の範囲）との関係から判定している。</p>
<p class="muted">確認の優先度 — <b class="pri p-high">高</b>退行の疑い、または よく使う文字（ASCII・Shift_JIS で表せる文字）の見た目・送り幅の変化
<b class="pri p-mid">中</b>そのほかの入力できる文字の変化・追加 <b class="pri p-low">低</b>見た目の変わらない変更・代替字形・使われないグリフ</p>
<div class="top">{{NAV}}<span class="sep"></span>
<button type="button" data-weight-select="400" aria-pressed="true">Regular</button>
<button type="button" data-weight-select="700" aria-pressed="false">Bold</button></div>
<details><summary>変更の意味の一覧</summary><table class="legend"><tbody>{{LEGEND}}</tbody></table></details>
{{SECTIONS}}
<script>
let weight = '400', pair = '0';
const picks = {};
function apply() {
  document.querySelectorAll('[data-weight-select]').forEach(b => b.setAttribute('aria-pressed', b.dataset.weightSelect === weight));
  document.querySelectorAll('[data-show-pair]').forEach(b => b.setAttribute('aria-pressed', b.dataset.showPair === pair));
  document.querySelectorAll('section.pair').forEach(section => {
    section.hidden = section.dataset.pair !== pair;
    const pick = picks[section.dataset.pair] || {cat: 'all', pri: 'all'};
    section.querySelectorAll('[data-weight]').forEach(el => {
      const cat = el.dataset.cat, pri = el.dataset.pri;
      el.hidden = el.dataset.weight !== weight
        || (cat !== undefined && pick.cat !== 'all' && cat !== pick.cat)
        || (pri !== undefined && pick.pri !== 'all' && pri !== pick.pri);
    });
    section.querySelectorAll('section.group').forEach(group => {
      group.hidden = ![...group.querySelectorAll('.card,.rest')].some(el => !el.hidden);
    });
    const label = [];
    if (pick.cat !== 'all') label.push(section.querySelector(`[data-group="${pick.cat}"] h4`)?.textContent || pick.cat);
    if (pick.pri !== 'all') label.push('優先度 ' + {high: '高', mid: '中', low: '低'}[pick.pri]);
    section.querySelector('output.current').textContent = label.join('・') || 'すべて';
  });
}
document.querySelectorAll('[data-weight-select]').forEach(b => b.addEventListener('click', () => { weight = b.dataset.weightSelect; apply(); }));
document.querySelectorAll('[data-show-pair]').forEach(b => b.addEventListener('click', () => { pair = b.dataset.showPair; apply(); }));
document.querySelectorAll('[data-pick-cat]').forEach(b => b.addEventListener('click', () => {
  const section = b.closest('section.pair');
  picks[section.dataset.pair] = {cat: b.dataset.pickCat, pri: b.dataset.pickPri};
  apply();
  if (b.closest('table.matrix')) section.querySelector('.filters').scrollIntoView({behavior: 'smooth'});
}));
apply();
</script></html>"""


if __name__ == "__main__":
    main()
