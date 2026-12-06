"""git の参照（タグ・ブランチ・コミット）から、その版の Utatane を生成する。

version_diff_report.py で過去の版と比べるためのもの。参照ごとに git worktree で
その版のソースを取り出し、その版の utatane.py で生成して tmp/versions/<参照>/ に置く。
生成済みで、参照が同じコミットを指していれば作り直さない。

ソースフォント（sourceFonts/）は git 管理外のものが多いので、その版で管理されていない
ファイルは今の作業ツリーの sourceFonts/ から補う（ソースフォント自体が変わった版は再現できない）。
生成に使う FontForge と ttx も今の環境のもの。

リポジトリ直下で、uv 経由で実行する（ttx を PATH に入れるため）:
    uv run python analysis/build_version.py Utatane_v1.3.2 master
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "tmp" / "versions"
WEIGHTS = ("Regular", "Bold")


def default_fontforge():
    candidates = [
        Path("C:/Program Files/FontForgeBuilds/bin/fontforge.exe"),
        REPO / "fontforge" / "build" / "bin" / "fontforge",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return shutil.which("fontforge") or "fontforge"


def git(*args, cwd=REPO):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout.strip()


def safe_name(ref):
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in ref)


def build(ref, fontforge, force=False):
    sha = git("rev-parse", f"{ref}^{{commit}}")
    out = OUT / safe_name(ref)
    stamp = out / "commit.txt"
    fonts = [out / f"Utatane-{w}.ttf" for w in WEIGHTS]
    if (
        not force
        and stamp.is_file()
        and stamp.read_text().strip() == sha
        and all(f.is_file() for f in fonts)
    ):
        print(f"{ref}: 生成済み（{sha[:7]}） {out}")
        return out

    work = OUT / f"{safe_name(ref)}-src"
    if work.exists():
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(work)], cwd=REPO, check=False
        )
        shutil.rmtree(work, ignore_errors=True)
    git("worktree", "add", "--detach", str(work), sha)
    try:
        sources = work / "sourceFonts"
        sources.mkdir(exist_ok=True)
        for path in (REPO / "sourceFonts").iterdir():
            if path.is_file() and not (sources / path.name).exists():
                shutil.copy2(path, sources / path.name)
        (work / "dist").mkdir(exist_ok=True)
        (work / "tmp").mkdir(exist_ok=True)

        print(f"{ref}: {sha[:7]} を生成中 …")
        log = OUT / f"{safe_name(ref)}.log"
        out.mkdir(parents=True, exist_ok=True)
        with log.open("w", encoding="utf-8", errors="replace") as handle:
            result = subprocess.run(
                [fontforge, "-lang=py", "-script", "utatane.py"],
                cwd=work,
                stdout=handle,
                stderr=subprocess.STDOUT,
                check=False,
            )
        built = [work / "dist" / f.name for f in fonts]
        if result.returncode != 0 or not all(f.is_file() for f in built):
            sys.exit(f"{ref}: 生成に失敗した（ログ: {log}）")
        for source, target in zip(built, fonts):
            shutil.copy2(source, target)
        stamp.write_text(sha + "\n")
        print(f"{ref}: {out}")
        return out
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(work)], cwd=REPO, check=False
        )
        shutil.rmtree(work, ignore_errors=True)
        subprocess.run(["git", "worktree", "prune"], cwd=REPO, check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "refs", nargs="+", help="git の参照（タグ・ブランチ・コミット）"
    )
    parser.add_argument("--fontforge", default=default_fontforge())
    parser.add_argument("--force", action="store_true", help="生成済みでも作り直す")
    args = parser.parse_args()
    if shutil.which("ttx") is None:
        sys.exit("ttx が見つからない。uv run 経由で実行する")
    for ref in args.refs:
        build(ref, args.fontforge, args.force)


if __name__ == "__main__":
    main()
