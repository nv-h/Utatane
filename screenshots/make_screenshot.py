"""README のスクリーンショット（ss1.png）を、dist/ のフォントから作る。

見本を HTML に組み、Edge か Chrome のヘッドレスモードで撮る。見本の文字がフォントに
無いと別のフォントで補われて気づけないので、撮る前に確かめて止まる。

リポジトリ直下で、uv 経由で実行する:
    uv run python screenshots/make_screenshot.py
"""

import argparse
import html
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont

REPO = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT = 1000, 1004

# {種類:文字列} は色分け
CODE = """\
{c:# コーディング用の等幅日本語フォント}
{k:def} {f:greet}(name: {t:str} | {k:None} = {s:"世界"}) -> {t:str}:
    {k:if} name {k:and} {f:len}(name) <= {n:0x1F}:
        {k:return} {s:f"こんにちは、}{n:{name}}{s:！"}
    {k:raise} {t:ValueError}({s:"名前が空か、長すぎます"})"""

LETTERS = """\
0O 1lI| 5S 8B 2Z  '"` .,:; ~- (){}[]<>  != <= => ->
全角スペース「　」が見える  縦棒 | || は破線で l や I と紛れない"""

# パブリックドメイン。本文は青空文庫による
# https://www.aozora.gr.jp/cards/000081/files/43752_17657.html
STORY = """\
　おかしなはがきが、ある土曜日の夕がた、一郎のうちにきました。

{s:かねた一郎さま　九月十九日}
{s:あなたは、ごきげんよろしいほで、けっこです。}
{s:あした、めんどなさいばんしますから、おいで}
{s:んなさい。とびどぐもたないでくなさい。}
                                {s:山ねこ　拝}
{c:── 宮沢賢治『どんぐりと山猫』}"""

ROWS = [
    ("フォント", "用途", "幅"),
    ("Ubuntu Mono", "英数字", "半角"),
    ("やさしさゴシック", "かな・記号", "全角"),
    ("M+ 1m", "漢字・罫線", "両方"),
]


def cells(text):
    """1:2 のマス目での幅（見本に使う字だけを見分ければよい）"""
    return sum(1 if ord(c) < 0x2E80 else 2 for c in text)


def table():
    widths = [max(map(cells, column)) for column in zip(*ROWS)]

    def rule(left, middle, right, line):
        return left + middle.join(line * (w + 2) for w in widths) + right

    def row(values):
        padded = (f" {v}{' ' * (w - cells(v))} " for v, w in zip(values, widths))
        return "│" + "│".join(padded) + "│"

    head, *body = ROWS
    return "\n".join(
        [
            rule("╭", "┬", "╮", "─"),
            row(head),
            rule("╞", "╪", "╡", "═"),
            *map(row, body),
            rule("╰", "┴", "╯", "─"),
        ]
    )


def braille_wave(columns=30, rows=4):
    """点字の 2×4 の点で描く波形"""
    bits = ((0x01, 0x02, 0x04, 0x40), (0x08, 0x10, 0x20, 0x80))
    grid = [[0x2800] * columns for _ in range(rows)]
    height = rows * 4 - 1
    for x in range(columns * 2):
        y = round((1 - math.sin(x / 5) * math.cos(x / 23)) / 2 * height)
        grid[y // 4][x // 2] |= bits[x % 2][y % 4]
    return "\n".join("".join(map(chr, line)) for line in grid)


TERMINAL = f"""\
{braille_wave()}

⠋ 生成中  ━━━━━━━━━━━━━━━━━╺━━  88%
⠿ 検査中  ████████████████▌░░░  83%"""


def markup(text):
    """{種類:文字列} を色付きの span にする"""
    parts = re.split(r"\{([a-z]):((?:\{\w+\}|[^{}])*)\}", text)
    out = []
    for index in range(0, len(parts), 3):
        out.append(html.escape(parts[index]))
        if index + 1 < len(parts):
            out.append(
                f'<span class="{parts[index + 1]}">{html.escape(parts[index + 2])}</span>'
            )
    return "".join(out)


def page(regular, bold):
    letters = html.escape(LETTERS)
    return f"""<!DOCTYPE html><html lang="ja"><meta charset="utf-8"><style>
@font-face{{font-family:U;src:url("{regular.as_uri()}");font-weight:400}}
@font-face{{font-family:U;src:url("{bold.as_uri()}");font-weight:700}}
*{{box-sizing:border-box}}
html{{background:#1d2021}}
body{{margin:0;padding:32px 40px;width:{WIDTH}px;color:#d4be98;font:400 24px/1.4 U}}
pre{{margin:0;font:inherit}}
section{{padding:0 0 22px;margin:0 0 22px;border-bottom:1px solid #3c3836}}
section:last-child{{border:0;margin:0;padding:0}}
b{{display:block;font-size:44px;line-height:1.2;margin-bottom:14px}}
b small{{font-size:24px;font-weight:400;color:#a89984}}
.bold{{font-weight:700;margin-top:10px}}
.cli{{display:flex;justify-content:space-between;font-size:22px;line-height:1}}
.wave{{color:#a9b665}}
.c{{color:#928374}}.k{{color:#ea6962}}.f{{color:#a9b665}}.t{{color:#d8a657}}
.s{{color:#89b482}}.n{{color:#d3869b}}
</style><body>
<section><b>Utatane <small>Regular / Bold</small></b><pre>{markup(CODE)}</pre></section>
<section><pre>{letters}</pre><pre class="bold">{letters}</pre></section>
<section class="cli"><pre>{html.escape(table())}</pre><pre class="wave">{html.escape(TERMINAL)}</pre></section>
<section><pre>{markup(STORY)}</pre></section>
</body></html>"""


def check_characters(path, text):
    cmap = TTFont(path).getBestCmap()
    missing = sorted({c for c in text if c not in " \n" and ord(c) not in cmap})
    if missing:
        sys.exit(f"{path.name} に無い文字がある: {' '.join(missing)}")


def default_browser():
    installed = (
        Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    )
    for path in installed:
        if path.is_file():
            return str(path)
    names = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")
    return next(filter(None, map(shutil.which, names)), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fonts", type=Path, default=REPO / "dist")
    parser.add_argument("--output", type=Path, default=REPO / "screenshots" / "ss1.png")
    parser.add_argument("--browser", default=default_browser())
    args = parser.parse_args()
    if not args.browser:
        sys.exit("Edge か Chrome が見つからない（--browser で指定する）")

    regular, bold = (
        (args.fonts / f"Utatane-{weight}.ttf").resolve()
        for weight in ("Regular", "Bold")
    )
    check_characters(regular, CODE + STORY + LETTERS + table() + TERMINAL)
    check_characters(bold, LETTERS)

    output = args.output.resolve()
    # ブラウザーの設定やロックに触れないよう、使い捨てのプロファイルで撮る
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        source = Path(work) / "sample.html"
        shot = Path(work) / "shot.png"
        source.write_text(page(regular, bold), encoding="utf-8")
        subprocess.run(
            [
                args.browser,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--no-first-run",
                "--allow-file-access-from-files",
                "--force-device-scale-factor=1.5",
                f"--user-data-dir={Path(work) / 'profile'}",
                f"--window-size={WIDTH},{HEIGHT}",
                f"--screenshot={shot}",
                source.as_uri(),
            ],
            check=True,
            timeout=60,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if not shot.is_file():
            sys.exit("スクリーンショットを撮れなかった")
        shutil.copyfile(shot, output)
    print(output)


if __name__ == "__main__":
    main()
