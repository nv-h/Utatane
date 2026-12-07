"""輪郭を一様に削る・太らせる・角を丸めるための道具（repair_regular_kana.py と prepare_mplus_kanji.py で使う）。

FontForge の Change Weight は、画の継ぎ目でトンガリが出たり画が欠けたりするので使わない。
代わりに、字の縁からの距離を格子で求め、その等高線を新しい輪郭にする:
- 距離 d の等高線（内側）= 縁から一様に d 削った形。外側の等高線 = 一様に太らせた形
- 削ってから同じだけ太らせると、外側の角だけが丸くなる（それ以外の形は変わらない）
- 画が重なった輪郭の内側の辺は、字の縁とみなさない
等高線は細かい折れ線なので、FontForge の simplify() で曲線に当てはめ、当てはめ前と形が
変わっていないかを確かめてから使う。

numpy・contourpy（matplotlib が入れる）・fontTools を使うので、uv の Python で実行する。
"""

import shutil
import subprocess
from pathlib import Path

import contourpy
import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from matplotlib.path import Path as MPath

REPO = Path(__file__).resolve().parent
STEP = 2.0  # 距離を求める格子の間隔
FIT_ERROR = 0.5  # 曲線に当てはめるときの許容誤差
NOISE = 3  # 形の差のうち、これより細いものは縁の誤差とみなす
FIT_GAP = 8.0  # 曲線に当てはめた線が、折れ線からこれ以上離れたら当てはめない


class FlattenPen(BasePen):
    """輪郭を折れ線（閉じた多角形の並び）にする"""

    def __init__(self, glyphset, steps=16):
        super().__init__(glyphset)
        self.steps = steps
        self.polygons = []
        self.current = []

    def _moveTo(self, p):
        self.current = [p]

    def _lineTo(self, p):
        self.current.append(p)

    def _curveToOne(self, p1, p2, p3):
        p0 = self.current[-1]
        for t in np.linspace(0, 1, self.steps + 1)[1:]:
            s = 1 - t
            self.current.append(
                tuple(
                    s**3 * a + 3 * s * s * t * b + 3 * s * t * t * c + t**3 * d
                    for a, b, c, d in zip(p0, p1, p2, p3)
                )
            )

    def _qCurveToOne(self, p1, p2):
        p0 = self.current[-1]
        for t in np.linspace(0, 1, self.steps + 1)[1:]:
            s = 1 - t
            self.current.append(
                tuple(
                    s * s * a + 2 * s * t * b + t * t * c for a, b, c in zip(p0, p1, p2)
                )
            )

    def _closePath(self):
        if len(self.current) >= 3:
            self.polygons.append(np.asarray(self.current, float))
        self.current = []

    _endPath = _closePath


def polygons(glyphset, name):
    pen = FlattenPen(glyphset)
    glyphset[name].draw(pen)
    return pen.polygons


def signed_area(q):
    return 0.5 * np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])


def inside(polys, pts):
    """塗られる点か（非ゼロ回転数）"""
    acc = np.zeros(len(pts), int)
    for q in polys:
        acc += np.where(
            MPath(q).contains_points(pts), 1 if signed_area(q) > 0 else -1, 0
        )
    return acc != 0


def boundary_segments(polys, maxlen=4.0):
    """字の縁になっている辺を細かく分けて返す（画が重なった輪郭の内側の辺は除く）"""
    starts, ends = [], []
    for q in polys:
        for a, b in zip(q, np.roll(q, -1, axis=0)):
            length = np.hypot(*(b - a))
            if length < 1e-6:
                continue
            t = np.linspace(0, 1, max(1, int(np.ceil(length / maxlen))) + 1)
            points = a + (b - a) * t[:, None]
            starts.append(points[:-1])
            ends.append(points[1:])
    a, b = np.concatenate(starts), np.concatenate(ends)
    mid, d = (a + b) / 2, b - a
    normal = np.column_stack([-d[:, 1], d[:, 0]]) / np.hypot(*d.T)[:, None]
    edge = inside(polys, mid + normal * 0.5) != inside(polys, mid - normal * 0.5)
    return a[edge], b[edge]


def field_grid(polys, margin):
    """輪郭の範囲を margin だけ広げた格子 (xs, ys)"""
    allp = np.concatenate(polys)
    (x0, y0) = np.floor(allp.min(0)) - margin
    (x1, y1) = np.ceil(allp.max(0)) + margin
    xs = np.arange(x0, x1 + STEP, STEP) + 0.013
    ys = np.arange(y0, y1 + STEP, STEP) + 0.017
    return xs, ys


def signed_field(polys, segments, band, grid=None):
    """縁からの符号つき距離（内側が正）を格子で返す。|距離| が band+4 を超えるところは ±999。
    grid: 格子 (xs, ys)。省略すると輪郭の範囲から作る"""
    if grid is None:
        grid = field_grid(polys, band + 6)
    xs, ys = grid
    X, Y = np.meshgrid(xs, ys)
    filled = inside(polys, np.column_stack([X.ravel(), Y.ravel()])).reshape(X.shape)
    dist = np.full(X.shape, np.inf)
    margin = band + 4
    for a, b in zip(*segments):
        lo, hi = np.minimum(a, b) - margin, np.maximum(a, b) + margin
        i0 = max(0, int((lo[0] - xs[0]) // STEP))
        i1 = min(len(xs), int((hi[0] - xs[0]) // STEP) + 2)
        j0 = max(0, int((lo[1] - ys[0]) // STEP))
        j1 = min(len(ys), int((hi[1] - ys[0]) // STEP) + 2)
        if i0 >= i1 or j0 >= j1:
            continue
        px, py = X[j0:j1, i0:i1], Y[j0:j1, i0:i1]
        ab = b - a
        t = np.clip(((px - a[0]) * ab[0] + (py - a[1]) * ab[1]) / (ab @ ab), 0, 1)
        d = np.hypot(a[0] + ab[0] * t - px, a[1] + ab[1] * t - py)
        np.minimum(dist[j0:j1, i0:i1], d, out=dist[j0:j1, i0:i1])
    dist = np.minimum(dist, 999.0)
    return xs, ys, np.where(filled, dist, -dist)


def nearest_on(segments, pts):
    """各点に最も近い縁の上の点"""
    a, b = segments
    ab = b - a
    length2 = np.maximum((ab * ab).sum(1), 1e-12)
    out = np.zeros_like(pts)
    for s in range(0, len(pts), 256):
        p = pts[s : s + 256]
        t = np.clip(((p[:, None, :] - a[None]) * ab[None]).sum(2) / length2[None], 0, 1)
        q = a[None] + ab[None] * t[..., None]
        k = ((q - p[:, None, :]) ** 2).sum(2).argmin(1)
        out[s : s + 256] = q[np.arange(len(p)), k]
    return out


def sharpen(line, segments, depth, cluster=5.0, min_len=6.0, limit=3.0):
    """削った等高線のうち、縁の1つの角からの距離でできた弧（白い部分の角の丸み）を、
    前後の辺を延ばした交点に置き換える"""
    n = len(line)
    near = nearest_on(segments, line)
    runs, start = [], 0
    for k in range(1, n + 1):
        if k == n or np.hypot(*(near[k % n] - near[start])) > cluster:
            if k - start >= 2:
                runs.append((start, k - 1))
            start = k
    keep, corner = np.ones(n, bool), {}
    for i0, i1 in runs:
        if np.sum(np.hypot(*np.diff(line[i0 : i1 + 1], axis=0).T)) < min_len:
            continue
        a0, a1 = line[(i0 - 3) % n], line[(i0 - 1) % n]
        b0, b1 = line[(i1 + 1) % n], line[(i1 + 3) % n]
        d1, d2 = a1 - a0, b1 - b0
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-9:
            continue
        w = b0 - a1
        x = a1 + d1 * (w[0] * d2[1] - w[1] * d2[0]) / den
        if np.hypot(*(x - near[i0])) > limit * depth:
            continue
        keep[i0 : i1 + 1] = False
        corner[i0] = x
    out = []
    for k in range(n):
        if k in corner:
            out.append(corner[k])
        if keep[k]:
            out.append(line[k])
    return np.asarray(out)


def simplify_line(points, eps=0.35):
    """Douglas–Peucker（閉じた折れ線）"""

    def rec(p):
        if len(p) < 3:
            return p
        a, b = p[0], p[-1]
        ab = b - a
        n = np.hypot(*ab)
        if n < 1e-9:
            dist = np.hypot(*(p - a).T)
        else:
            dist = np.abs(ab[0] * (p[:, 1] - a[1]) - ab[1] * (p[:, 0] - a[0])) / n
        i = int(np.argmax(dist))
        if dist[i] <= eps:
            return np.array([a, b])
        return np.vstack([rec(p[: i + 1])[:-1], rec(p[i:])])

    far = int(np.argmax(np.hypot(*(points - points[0]).T)))
    loop = np.vstack([points, points[:1]])
    return np.vstack([rec(loop[: far + 1])[:-1], rec(loop[far:])[:-1]])


def oriented(loops):
    """入れ子の深さで向きを揃える（外側は時計回り、穴は反時計回り）"""
    out = []
    for i, q in enumerate(loops):
        depth = sum(
            MPath(o).contains_point(q[0]) for j, o in enumerate(loops) if j != i
        )
        clockwise = depth % 2 == 0
        out.append(q[::-1] if (signed_area(q) < 0) != clockwise else q)
    return out


def offset(polys, d, sharp_inner=False):
    """縁から d だけ内側（d < 0 なら外側）の輪郭（折れ線）。
    sharp_inner: 削ったときに白い部分の角を尖らせる（削るだけで太らせ直さない場合に使う）"""
    if not polys:
        return []
    segments = boundary_segments(polys)
    xs, ys, z = signed_field(polys, segments, abs(d))
    loops = []
    for line in contourpy.contour_generator(xs, ys, z, line_type="Separate").lines(d):
        line = np.asarray(line)
        if np.allclose(line[0], line[-1]):
            line = line[:-1]
        if len(line) < 4 or abs(signed_area(line)) < 4:
            continue
        if sharp_inner and d > 0:
            line = sharpen(line, segments, d)
        loops.append(simplify_line(line))
    return oriented(loops)


def rounded(polys, radius, grow=0.0):
    """外側の角を半径 radius で丸め、さらに grow だけ太らせる"""
    if radius <= 0:
        return offset(polys, -grow) if grow else polys
    return offset(offset(polys, radius), -(radius + grow))


def grid_mask(polys, xs, ys):
    """格子点 (xs × ys) が字の中にあるか（非ゼロ回転数）。行ごとに辺との交わりの向きを足し合わせる"""
    winding = np.zeros((len(ys), len(xs) + 1), dtype=np.int32)
    if polys:
        a = np.concatenate(polys)
        b = np.concatenate([np.roll(p, -1, axis=0) for p in polys])
        up = b[:, 1] > a[:, 1]
        lo = np.where(up, a[:, 1], b[:, 1])
        hi = np.where(up, b[:, 1], a[:, 1])
        # 行 y と交わる辺（lo <= y < hi）
        e, r = np.nonzero((ys[None, :] >= lo[:, None]) & (ys[None, :] < hi[:, None]))
        t = (ys[r] - a[e, 1]) / (b[e, 1] - a[e, 1])
        x = a[e, 0] + t * (b[e, 0] - a[e, 0])
        # 交わりより右の格子点に向きを足す
        col = np.clip(np.ceil((x - xs[0]) / (xs[1] - xs[0])).astype(int), 0, len(xs))
        np.add.at(winding, (r, col), np.where(up[e], 1, -1))
    return np.cumsum(winding, axis=1)[:, :-1] != 0


def mask_loops(xs, ys, mask):
    """格子の塗り分けの境目を輪郭（折れ線）にする"""
    loops = []
    gen = contourpy.contour_generator(xs, ys, mask.astype(float), line_type="Separate")
    for line in gen.lines(0.5):
        line = np.asarray(line)
        if np.allclose(line[0], line[-1]):
            line = line[:-1]
        if len(line) >= 4 and abs(signed_area(line)) >= 4:
            loops.append(line)
    return oriented(loops)


def blobs(polys, grid, min_area=400.0):
    """つながった塊ごとの格子のマスク（面積 min_area 未満の塊は除く）"""
    xs, ys = grid
    mask = grid_mask(polys, xs, ys)
    X, Y = np.meshgrid(xs, ys)
    points = np.column_stack([X.ravel(), Y.ravel()])
    out = []
    # 外周（時計回り）ごとに、その内側で塗られるところ。大きい外周から順に、内側の外周の分を除く
    outers = sorted(
        (q for q in mask_loops(xs, ys, mask) if signed_area(q) < 0),
        key=signed_area,
    )
    taken = np.zeros_like(mask)
    for q in reversed(outers):
        inner = MPath(q).contains_points(points).reshape(mask.shape) & mask & ~taken
        taken |= inner
        if inner.sum() * STEP * STEP >= min_area:
            out.append(inner)
    return out


def dilate_mask(mask, steps):
    for _ in range(steps):
        grown = mask.copy()
        grown[1:] |= mask[:-1]
        grown[:-1] |= mask[1:]
        grown[:, 1:] |= mask[:, :-1]
        grown[:, :-1] |= mask[:, 1:]
        mask = grown
    return mask


def separate_strokes(loops, reference, near=40.0, grow=1.5, open_r=18.0, ring_gap=15.0):
    """削った形 loops が、手本 reference では離れていた塊（濁点と本体など）をつないでいたら、
    つなぎ目で切り離す。返り値: (輪郭, 切り離した塊の組の数)

    つなぎ目の近く（塊どうしの中間から near 以内）では、どの塊に一番近いかで分け、
    - 一番大きい塊（本体）: 手本の形を grow だけ太らせた形に収める
    - 穴のある塊（半濁点の輪）: 手本の輪には継ぎ目のトンガリがあるので形は使わず、
      塊どうしの中間から ring_gap 以上離れたところだけ残す
    - ほかの塊（濁点など）: 手本の形のトンガリを半径 open_r で丸めて消し、grow だけ太らせた形に収める
    """
    if not loops or not reference:
        return loops, 0
    grid = field_grid(loops + reference, near + 12)
    xs, ys = grid
    refs = blobs(reference, grid)
    groups = []
    for own in blobs(loops, grid):
        parts = [r for r in refs if (r & own).sum() > 0.5 * r.sum()]
        if len(parts) >= 2:
            groups.append((own, parts))
    if not groups:
        return loops, 0

    def field(polys):
        return signed_field(polys, boundary_segments(polys), near + 20, grid)[2]

    z = field(loops)
    for own, parts in groups:
        shapes = [mask_loops(xs, ys, r) for r in parts]
        zs = np.stack([field(s) for s in shapes])
        d = np.maximum(-zs, 0)
        order = np.argsort(d, axis=0)
        ds = np.take_along_axis(d, order, axis=0)
        owner, between = order[0], ds[1] - ds[0]
        body = int(np.argmax([r.sum() for r in parts]))
        limits = []
        for i, shape in enumerate(shapes):
            if i == body:
                limits.append(zs[i] + grow)
            elif len(shape) > 1:
                limits.append((between - 2 * ring_gap) / 2)
            else:
                limits.append(field(rounded(shape, open_r)) + grow)
        limit = np.take_along_axis(np.stack(limits), owner[None], axis=0)[0]
        zone = dilate_mask(own, 3) & (between < near) & (ds[0] < 999)
        z = np.where(zone, np.minimum(z, limit), z)
    return mask_loops_from_field(xs, ys, z), len(groups)


def mask_loops_from_field(xs, ys, z):
    """格子の値 z の 0 の等高線を輪郭にする"""
    loops = []
    for line in contourpy.contour_generator(xs, ys, z, line_type="Separate").lines(0):
        line = np.asarray(line)
        if np.allclose(line[0], line[-1]):
            line = line[:-1]
        if len(line) >= 4 and abs(signed_area(line)) >= 4:
            loops.append(simplify_line(line))
    return oriented(loops)


def opened(mask, k):
    """幅 2k より細い部分を消す"""
    out = mask.copy()
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            if dx * dx + dy * dy <= k * k:
                out &= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


def difference(polys_a, polys_b, noise=NOISE):
    """a にだけある部分と b にだけある部分の面積（1単位の格子。noise より細い差は除く）"""
    if not polys_a and not polys_b:
        return 0, 0
    allp = np.concatenate(polys_a + polys_b)
    (x0, y0), (x1, y1) = allp.min(0) - 8, allp.max(0) + 8
    X, Y = np.meshgrid(np.arange(x0, x1) + 0.37, np.arange(y0, y1) + 0.61)
    pts = np.column_stack([X.ravel(), Y.ravel()])
    a = inside(polys_a, pts).reshape(X.shape) if polys_a else np.zeros(X.shape, bool)
    b = inside(polys_b, pts).reshape(X.shape) if polys_b else np.zeros(X.shape, bool)
    return int(opened(a & ~b, noise).sum()), int(opened(b & ~a, noise).sum())


def loops_glyph(loops):
    """折れ線の輪郭から TrueType のグリフを作る（座標は整数に丸める）"""
    pen = TTGlyphPen(None)
    for q in loops:
        q = np.round(q).astype(int)
        q = q[[0] + [k for k in range(1, len(q)) if (q[k] != q[k - 1]).any()]]
        if len(q) < 3:
            continue
        pen.moveTo(tuple(map(int, q[0])))
        for p in q[1:]:
            pen.lineTo(tuple(map(int, p)))
        pen.closePath()
    return pen.glyph()


def set_glyph(font, name, glyph):
    """グリフを置き換え、hmtx の左の余白を輪郭に合わせる（合わせないと字が横にずれる）"""
    glyf = font["glyf"]
    glyf[name] = glyph
    glyph.recalcBounds(glyf)
    font["hmtx"][name] = (font["hmtx"][name][0], getattr(glyph, "xMin", 0))


FIT_SCRIPT = """
import sys
import fontforge
src, dst, err, listing = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
names = open(listing, encoding="utf-8").read().split()
f = fontforge.open(src)
f.is_quadratic = False
for n in names:
    g = f[n]
    g.simplify(err, ("smoothcurves", "mergelines", "setstarttoextremum", "removesingletonpoints"), 0.2, 0.1, 0)
    g.addExtrema()
    g.round()
    g.correctDirection()
f.generate(dst)
"""


def default_fontforge():
    for path in (
        Path("C:/Program Files/FontForgeBuilds/bin/fontforge.exe"),
        REPO / "fontforge" / "build" / "bin" / "fontforge",
    ):
        if path.is_file():
            return str(path)
    return shutil.which("fontforge") or "fontforge"


def fit_curves(font, outlines, work, fontforge):
    """折れ線の輪郭（{グリフ名: 輪郭}）を FontForge で曲線に当てはめたフォントを返す。
    font 自体は変えない。当てはめた形は check_fit() で確かめてから copy_glyph() で移す"""
    work = Path(work)
    raw, fit = work / "raw.ttf", work / "fit.ttf"
    script, listing = work / "fit.py", work / "names.txt"
    font.save(raw)
    draft = TTFont(raw)
    for name, loops in outlines.items():
        set_glyph(draft, name, loops_glyph(loops))
    draft.save(raw)
    script.write_text(FIT_SCRIPT, encoding="utf-8")
    listing.write_text("\n".join(outlines), encoding="utf-8")
    subprocess.run(
        [
            fontforge,
            "-lang=py",
            "-script",
            str(script),
            str(raw),
            str(fit),
            str(FIT_ERROR),
            str(listing),
        ],
        check=True,
        capture_output=True,
    )
    return TTFont(fit)


def edges(polys):
    """輪郭の辺 (始点, 終点)"""
    return (
        np.concatenate(polys),
        np.concatenate([np.roll(q, -1, axis=0) for q in polys]),
    )


def outline_gap(polys_a, polys_b):
    """2つの輪郭の線どうしの離れ（片方の線の上の点から、もう片方の線までの距離の最大。両向き）"""
    if not polys_a or not polys_b:
        return 0.0 if not polys_a and not polys_b else np.inf
    gap = 0.0
    for p, q in ((polys_a, polys_b), (polys_b, polys_a)):
        pts = np.concatenate(p)
        gap = max(gap, float(np.hypot(*(nearest_on(edges(q), pts) - pts).T).max()))
    return gap


def check_fit(fitted, name, loops):
    """曲線に当てはめた形が折れ線と同じか。
    面積の差（細い差は除く）が無く、線どうしの離れも FIT_GAP 以内であること
    （曲線が行き過ぎてできた細いトンガリは、面積の差では見えないため）"""
    glyphset = fitted.getGlyphSet()
    bounds = BoundsPen(glyphset)
    glyphset[name].draw(bounds)
    if bounds.bounds is None or not loops:
        return bounds.bounds is None and not loops

    # 格子に落とす前に曲線の極値を調べる。細い突起でも生成時の縮小を引き起こす。
    points = np.concatenate(loops)
    expected = np.concatenate((points.min(axis=0), points.max(axis=0)))
    if np.any(np.abs(expected - bounds.bounds) > FIT_GAP):
        return False

    got = polygons(glyphset, name)
    return not any(difference(got, loops)) and outline_gap(got, loops) <= FIT_GAP


def copy_glyph(src, dst, name):
    glyph = src["glyf"][name]
    glyph.expand(src["glyf"])
    set_glyph(dst, name, glyph)
