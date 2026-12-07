"""GitHub で公開したリリースどうしの違いを、version_diff_report.py の HTML にまとめる。

リリースに添付したアーカイブ（.7z / .zip）を gh でダウンロードし、Utatane-Regular.ttf と
Utatane-Bold.ttf を tmp/releases/ 以下のリポジトリ・タグ別の場所に取り出す（取り出し済みなら使い回す）。
配布したフォントそのものを比べるので、ソースから作り直した版（build_version.py）と違い、
当時の FontForge やソースフォントによる差もそのまま出る。

リリースは公開日の順に並べ、隣どうしを比べる。フォントを添付していないリリースは飛ばし、
そのリリースノートは次の版への組にまとめて出す。間のコミットはタグから求める。

リポジトリ直下で、uv 経由で実行する（gh と 7z が要る）:
    uv run python analysis/release_diff_report.py
    uv run python analysis/release_diff_report.py --since Utatane_v1.1.0 --current 今回=dist
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from hashlib import sha256
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "tmp" / "releases"
FONTS = ("Utatane-Regular.ttf", "Utatane-Bold.ttf")
ARCHIVES = (".7z", ".zip")


def gh(*args):
    return subprocess.run(
        ["gh", *args],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout


def releases(repo):
    """公開済みのリリース（古い順）"""
    items = json.loads(
        gh(
            "release",
            "list",
            "-R",
            repo,
            "--limit",
            "1000",
            "--json",
            "tagName,publishedAt,isDraft",
        )
    )
    items = [r for r in items if not r["isDraft"]]
    return sorted(items, key=lambda r: r["publishedAt"])


def seven_zip():
    for candidate in (
        shutil.which("7z"),
        shutil.which("7za"),
        "C:/Program Files/7-Zip/7z.exe",
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def extract(archive, target):
    """アーカイブから Utatane-*.ttf だけを target に取り出す"""
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        work = Path(work)
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as z:
                z.extractall(work)
        else:
            tool = seven_zip()
            if tool is None:
                sys.exit(f"{archive.name}: 7z が見つからない（7-Zip を入れる）")
            subprocess.run(
                [tool, "x", "-y", f"-o{work}", str(archive)],
                check=True,
                capture_output=True,
            )
        for name in FONTS:
            found = sorted(work.rglob(name), key=lambda p: len(p.parts))
            if not found:
                return False
            shutil.copy2(found[0], target / name)
    return True


def release_dir(repo, tag):
    """リリースごとの置き場所（リポジトリとタグで分ける）"""
    # タグには / を含められ、大文字・小文字だけ異なるタグも区別する。
    tag_key = sha256(tag.encode("utf-8")).hexdigest()
    return OUT / repo.lower() / tag_key


def fetch(repo, tag):
    """リリースのフォントとリリースノートを release_dir() に置く。フォントが無ければ None"""
    target = release_dir(repo, tag)
    info = json.loads(gh("release", "view", tag, "-R", repo, "--json", "assets,body"))
    target.mkdir(parents=True, exist_ok=True)
    (target / "notes.md").write_text(info["body"] or "", encoding="utf-8")
    if all((target / name).is_file() for name in FONTS):
        return target

    assets = [a for a in info["assets"] if a["name"].lower().endswith(ARCHIVES)]
    if not assets:
        print(f"{tag}: フォントの添付が無いので飛ばす")
        return None
    # 添付の名前はタグをまたいで同じことがある（Utatane.zip など）ので、タグごとに分ける
    downloads = target / "_downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    for asset in assets:
        print(f"{tag}: {asset['name']} をダウンロード中 …")
        gh(
            "release",
            "download",
            tag,
            "-R",
            repo,
            "-p",
            asset["name"],
            "-D",
            str(downloads),
            "--skip-existing",
        )
        if extract(downloads / asset["name"], target):
            return target
    print(f"{tag}: 添付に {' / '.join(FONTS)} が無いので飛ばす")
    return None


def label_of(tag):
    return tag.removeprefix("Utatane_")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default="nv-h/Utatane", help="GitHub のリポジトリ")
    parser.add_argument("--since", help="このタグ以降のリリースだけ比べる")
    parser.add_argument(
        "--current",
        action="append",
        default=[],
        help="最後に加える版（ラベル=フォントのあるディレクトリ。例: 今回=dist。git の参照は HEAD とみなす）",
    )
    parser.add_argument(
        "--output", type=Path, default=REPO / "tmp" / "version-diff" / "releases.html"
    )
    args = parser.parse_args()
    if shutil.which("gh") is None:
        sys.exit("gh（GitHub CLI）が見つからない")

    items = releases(args.repo)
    if args.since:
        tags = [r["tagName"] for r in items]
        if args.since not in tags:
            sys.exit(f"{args.since} というリリースは無い（{', '.join(tags)}）")
        items = items[tags.index(args.since) :]

    versions, refs, notes = [], [], []
    pending = []  # フォントの無いリリースのノート（次の版にまとめる）
    for release in items:
        tag = release["tagName"]
        directory = fetch(args.repo, tag)
        text = (
            (release_dir(args.repo, tag) / "notes.md")
            .read_text(encoding="utf-8")
            .strip()
        )
        date = release["publishedAt"][:10]
        pending.append(f"## {tag}（{date}）\n\n{text or '（説明なし）'}")
        if directory is None:
            continue
        label = label_of(tag)
        versions.append(f"{label}={directory}")
        if (
            subprocess.run(
                ["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                cwd=REPO,
                capture_output=True,
                check=False,
            ).returncode
            == 0
        ):
            refs.append(f"{label}={tag}")
        if len(versions) > 1:
            path = directory / "notes-pair.md"
            path.write_text("\n\n".join(pending), encoding="utf-8")
            notes.append(f"{label}={path}")
        pending = []

    for current in args.current:
        label, _ = current.split("=", 1)
        versions.append(current)
        refs.append(f"{label}=HEAD")
    if len(versions) < 2:
        sys.exit("比べられる版が2つ未満")

    command = [sys.executable, str(REPO / "analysis" / "version_diff_report.py")]
    for flag, values in (("--version", versions), ("--ref", refs), ("--notes", notes)):
        for value in values:
            command += [flag, value]
    command += ["--output", str(args.output)]
    subprocess.run(command, cwd=REPO, check=True)


if __name__ == "__main__":
    main()
