# /// script
# requires-python = ">=3.13,<3.14"
# dependencies = ["fonttools==4.68.0", "glyphsLib==6.12.5"]
# ///

"""Download pinned M+ inputs and compare Unicode coverage to TESTFLIGHT 063a."""

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import unicodedata as ucd
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatchcase
from pathlib import Path

from fontTools.ttLib import TTFont
from glyphsLib import GSFont

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
# Downloads and results can be regenerated, so keep them in the ignored tmp/.
OUTPUT = REPO / "tmp" / "mplus-legacy"
MIRROR = "https://ftp.jaist.ac.jp/pub/osdn.net/mplus-fonts/62344/"
BASELINE = "063a-ttf"
LICENSE_NAMES = {"license_e", "license_j", "license.md", "ofl.txt"}
FONT_EXTENSIONS = {".ttf", ".otf", ".woff", ".glyphs"}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(url, path, expected=None):
    if path.is_file() and (expected is None or sha256(path) == expected):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    for attempt in range(3):
        try:
            with (
                urllib.request.urlopen(url, timeout=120) as response,
                temporary.open("wb") as output,
            ):
                shutil.copyfileobj(response, output)
            actual = sha256(temporary)
            if expected and actual != expected:
                raise ValueError(f"SHA256 mismatch for {url}: {actual}")
            temporary.replace(path)
            return
        except OSError:
            if attempt == 2:
                raise
        finally:
            temporary.unlink(missing_ok=True)


def ordinary(path):
    return not any(part.startswith("._") or part == "__MACOSX" for part in path.parts)


def extract(archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as source:
            source.extractall(
                destination, [n for n in source.namelist() if ordinary(Path(n))]
            )
    else:
        with tarfile.open(archive) as source:
            source.extractall(destination, filter="data")


def git(repo, *args, **kwargs):
    return subprocess.check_output(["git", "-C", str(repo), *args], **kwargs)


def git_text(repo, *args):
    return git(repo, *args).decode("utf-8", errors="replace").strip()


def get_repo(work, name, slug):
    repo = work / "git" / f"{name}.git"
    if not (repo / "HEAD").is_file():
        repo.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "git",
                "clone",
                "--mirror",
                "--filter=blob:none",
                f"https://github.com/{slug}.git",
                str(repo),
            ],
            check=True,
        )
    return repo


def git_files(repo, commit):
    return git_text(
        repo, "ls-tree", "-r", "--full-tree", "--name-only", commit
    ).splitlines()


def get_snapshot(work, repo, slug, spec):
    revision = git_text(repo, "rev-parse", f"{spec['commit']}^{{commit}}")
    date = git_text(repo, "show", "-s", "--format=%aI", revision)
    root = work / "extracted" / spec["id"]
    paths = [
        path
        for path in git_files(repo, revision)
        if any(fnmatchcase(path, pattern) for pattern in spec["paths"])
        and not path.endswith(tuple(spec.get("omit_suffixes", [])))
    ]
    if not paths:
        raise ValueError(f"No matching paths in {slug}@{revision}")
    missing = [p for p in paths if not (root / p).is_file()]
    if missing:
        # Archive the SVG tree in one call to stay within the Windows command limit.
        svg_root = "sources/obsolete/svg.d/kanji"
        archive_paths = [p for p in missing if not p.startswith(svg_root + "/")]
        if len(archive_paths) != len(missing):
            archive_paths.append(svg_root)
        archive_path = work / f"{spec['id']}.tar"
        with archive_path.open("wb") as output:
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(repo),
                    "archive",
                    "--format=tar",
                    revision,
                    "--",
                    *archive_paths,
                ],
                stdout=output,
                check=True,
            )
        with tarfile.open(archive_path) as archive:
            archive.extractall(
                root, [archive.getmember(p) for p in missing], filter="data"
            )
        archive_path.unlink()
    for rel in paths:
        path = root / rel
        if path.stat().st_size > 200:
            continue
        match = re.match(
            rb"version https://git-lfs.github.com/spec/v1\r?\noid sha256:([\da-f]{64})",
            path.read_bytes(),
        )
        if match:
            encoded = urllib.parse.quote(rel)
            fetch(
                f"https://media.githubusercontent.com/media/{slug}/{revision}/{encoded}",
                path,
                match[1].decode(),
            )
    return root, revision, date, paths


def jis_levels():
    levels = defaultdict(set)
    plane2_rows = (1, 3, 4, 5, 8, 12, 13, 14, 15, *range(78, 95))
    for plane, rows in [(1, range(14, 95)), (2, plane2_rows)]:
        for row in rows:
            for cell in range(1, 95):
                key = bytes((row + 0xA0, cell + 0xA0))
                if plane == 2:
                    level, key = 4, b"\x8f" + key
                elif 16 <= row <= 46 or row == 47 and cell <= 51:
                    level = 1
                elif 48 <= row <= 83 or row == 84 and cell <= 6:
                    level = 2
                else:
                    level = 3
                try:
                    char = key.decode("euc_jis_2004")
                except UnicodeDecodeError:
                    continue
                if len(char) == 1:
                    levels[level].add(ord(char))
    assert [len(levels[k]) for k in range(1, 5)] == [2965, 3390, 1259, 2436]
    return levels


def kanji(cp):
    return ucd.name(chr(cp), "").startswith(
        ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")
    )


def cmap_set(mapping):
    return {
        cp
        for cp, glyph in mapping.items()
        if glyph != ".notdef" and ucd.category(chr(cp)) != "Cs"
    }


def ivs_set(font):
    return {
        (cp, selector)
        for table in font["cmap"].tables
        if table.format == 14
        for selector, entries in table.uvsDict.items()
        for cp, _ in entries
    }


def font_data(path):
    if path.suffix == ".glyphs":
        font = GSFont(path)
        cps = {int(cp, 16) for g in font.glyphs if g.export for cp in g.unicodes}
        return (
            cps,
            set(),
            {
                "kind": "glyphs_explicit_unicode",
                "family": font.familyName,
                "style": "source",
                "version": f"{font.versionMajor}.{font.versionMinor:03}",
                "glyphs": len(font.glyphs),
                "masters": len(font.masters),
                "copyright": font.copyright,
                "internal_license": font.customParameters["license"] or "",
                "internal_license_url": font.customParameters["licenseURL"] or "",
            },
        )
    with TTFont(path) as font:
        names = font["name"]
        best = cmap_set(font.getBestCmap() or {})
        unicode_tables = [
            t for t in font["cmap"].tables if t.isUnicode() and t.format != 14
        ]
        union = set().union(*(cmap_set(t.cmap) for t in unicode_tables))
        ivs = ivs_set(font)
        return (
            best,
            ivs,
            {
                "kind": path.suffix[1:],
                "family": names.getBestFamilyName(),
                "style": names.getBestSubFamilyName(),
                "version": names.getDebugName(5),
                "glyphs": font["maxp"].numGlyphs,
                "unicode_union": len(union),
                "union_only": len(union - best),
                "ivs_sequences": len(ivs),
                "cmap_tables": ";".join(
                    f"{t.platformID}/{t.platEncID}/{t.format}:{len(cmap_set(t.cmap))}"
                    for t in unicode_tables
                ),
                "fsType": font["OS/2"].fsType if "OS/2" in font else "",
                "copyright": names.getDebugName(0),
                "internal_license": names.getDebugName(13),
                "internal_license_url": names.getDebugName(14),
                "name_license_records": json.dumps(
                    [
                        [
                            n.nameID,
                            n.platformID,
                            n.platEncID,
                            n.langID,
                            n.toUnicode(errors="replace"),
                        ]
                        for n in names.names
                        if n.nameID in (13, 14)
                    ],
                    ensure_ascii=False,
                ),
            },
        )


def digest_set(cps):
    return hashlib.sha256(
        " ".join(f"{cp:X}" for cp in sorted(cps)).encode()
    ).hexdigest()[:16]


def coverage(cps, levels):
    return {
        "unicode": len(cps),
        "kanji": sum(map(kanji, cps)),
        **{f"jis{level}": len(cps & group) for level, group in levels.items()},
        "controls": sum(ucd.category(chr(cp)) == "Cc" for cp in cps),
        "private_use": sum(ucd.category(chr(cp)) == "Co" for cp in cps),
        "supplementary": sum(cp > 0xFFFF for cp in cps),
        "set_id": digest_set(cps),
    }


def csv_write(path, rows, empty_fields=()):
    rows = list(rows)
    fields = list(dict.fromkeys(key for row in rows for key in row)) or list(
        empty_fields
    )
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def comparisons(entries, out, levels):
    baseline = {
        Path(row["path"]).stem: (row, cps, ivs)
        for row, cps, ivs in entries
        if row["input"] == BASELINE
    }
    deltas, ivs_deltas = {}, {}
    pairs = []
    for row, cps, ivs in entries:
        stem = Path(row["path"]).stem
        if row["input"] == BASELINE:
            continue
        reference = baseline.get(stem, baseline["mplus-1p-regular"])
        old_row, old, old_ivs = reference
        mode = "same_filename_stem" if stem in baseline else "1p_regular_reference"
        if (
            row["kind"] == "svg_codemap"
            or stem.lower().startswith("kanji")
            or stem == "MPLUS-Kanji"
        ):
            old = {cp for cp in old if kanji(cp)}
            cps = {cp for cp in cps if kanji(cp)}
            mode = "1p_regular_kanji_reference"
        add, remove = cps - old, old - cps
        delta_id = f"{digest_set(old)}-{digest_set(cps)}"
        deltas[delta_id] = (add, remove)
        pair = {
            "input": row["input"],
            "path": row["path"],
            "comparison": mode,
            "base_path": old_row["path"],
            "delta_id": delta_id,
            "add": len(add),
            "remove": len(remove),
            "add_kanji": sum(map(kanji, add)),
            "remove_kanji": sum(map(kanji, remove)),
            "same_file_sha256": row["sha256"] == old_row["sha256"],
        }
        if row["kind"] in {"ttf", "otf", "woff"}:
            ivs_add, ivs_remove = ivs - old_ivs, old_ivs - ivs
            serialized = repr((sorted(ivs_add), sorted(ivs_remove))).encode()
            key = hashlib.sha256(serialized).hexdigest()[:16]
            ivs_deltas[key] = (ivs_add, ivs_remove)
            pair.update(
                ivs_delta_id=key, ivs_add=len(ivs_add), ivs_remove=len(ivs_remove)
            )
        pairs.append(pair)
    mono_row, mono, _ = baseline["mplus-1m-regular"]
    prop_row, prop, _ = baseline["mplus-1p-regular"]
    key = f"{digest_set(mono)}-{digest_set(prop)}"
    deltas[key] = (prop - mono, mono - prop)
    pairs.append(
        {
            "input": BASELINE,
            "path": prop_row["path"],
            "comparison": "1m_to_1p_regular",
            "base_path": mono_row["path"],
            "delta_id": key,
            "add": len(prop - mono),
            "remove": len(mono - prop),
            "add_kanji": sum(map(kanji, prop - mono)),
            "remove_kanji": sum(map(kanji, mono - prop)),
            "same_file_sha256": False,
        }
    )
    csv_write(out / "diff_index.csv", pairs)
    csv_write(
        out / "diff_characters.csv",
        (
            {
                "delta_id": key,
                "change": change,
                "codepoint": f"U+{cp:04X}",
                "character": chr(cp) if chr(cp).isprintable() else "",
                "unicode_name": ucd.name(chr(cp), ""),
                "kanji": kanji(cp),
                "jis_level": next(
                    (level for level, group in levels.items() if cp in group), ""
                ),
            }
            for key, (added, removed) in sorted(deltas.items())
            for change, values in (("added", added), ("removed", removed))
            for cp in sorted(values)
        ),
    )
    csv_write(
        out / "diff_variation_sequences.csv",
        (
            {
                "ivs_delta_id": key,
                "change": change,
                "base_codepoint": f"U+{cp:04X}",
                "selector": f"U+{selector:04X}",
                "base_character": chr(cp),
            }
            for key, (added, removed) in sorted(ivs_deltas.items())
            for change, values in (("added", added), ("removed", removed))
            for cp, selector in sorted(values)
        ),
    )


def audit_git(repos, slugs, out):
    refs, commits, changes = [], [], []
    for name, repo in repos.items():
        for line in git_text(
            repo, "for-each-ref", "--format=%(refname)%09%(objectname)"
        ).splitlines():
            ref, revision = line.split("\t")
            refs.append({"repo": slugs[name], "ref": ref, "commit": revision})
        log_format = "%H%x1f%P%x1f%aI%x1f%cI%x1f%s"
        for line in git_text(
            repo, "log", "--all", "--reverse", f"--format={log_format}"
        ).splitlines():
            revision, parents, author_date, commit_date, subject = line.split("\x1f", 4)
            commits.append(
                {
                    "repo": slugs[name],
                    "commit": revision,
                    "parents": parents,
                    "author_date": author_date,
                    "commit_date": commit_date,
                    "subject": subject,
                }
            )
        files = [
            f":(icase,glob)**/{pattern}"
            for pattern in ("ofl*", "license*", "copying*", "*063a*", "*063b*")
        ]
        for line in git_text(
            repo,
            "log",
            "--all",
            "--full-history",
            "--name-status",
            "--format=@%H%x1f%aI",
            "--",
            *files,
        ).splitlines():
            if line.startswith("@"):
                revision, date = line[1:].split("\x1f")
            elif "\t" in line:
                status, path = line.split("\t", 1)
                changes.append(
                    {
                        "repo": slugs[name],
                        "commit": revision,
                        "date": date,
                        "status": status,
                        "path": path,
                    }
                )
    csv_write(out / "git_refs.csv", refs)
    csv_write(out / "git_commits.csv", commits)
    csv_write(out / "git_license_events.csv", changes)


def svg_codemap(root):
    """Count explicit Unicode positions on sheets present in the recovered CVS tree."""
    files = sorted(root.glob("*/codemap"))
    cps = set()
    for table in files:
        for line in table.read_bytes().splitlines():
            if not line.strip() or line.lstrip().startswith(b"#"):
                continue
            name, *slots = line.split()
            if (
                name.endswith(b".svg")
                and (table.parent / name.decode("ascii")).is_file()
            ):
                for slot in slots:
                    cps.update(
                        int(code, 16)
                        for code in re.findall(
                            rb"(?:^|,)0x([a-fA-F0-9]+)u(?=,|$)", slot
                        )
                    )
    return {cp for cp in cps if kanji(cp)}, len(files)


def compare_063b_widths(roots, out):
    def advances(root):
        for file in sorted(root.rglob("*.ttf")):
            if not ordinary(file.relative_to(root)):
                continue
            with TTFont(file) as font:
                metrics = font["hmtx"].metrics
                values = {
                    cp: metrics[name][0] for cp, name in font.getBestCmap().items()
                }
                yield file.name, (font["head"].unitsPerEm, values)

    baseline = dict(advances(roots[BASELINE]))
    rows = []
    for name, (upm, new) in advances(roots["063b-backup"]):
        old_upm, old = baseline[name]
        if old_upm != upm:
            raise ValueError(f"Units per em changed for {name}")
        for cp in sorted(old.keys() & new.keys()):
            if old[cp] != new[cp]:
                rows.append(
                    {
                        "file": name,
                        "codepoint": f"U+{cp:04X}",
                        "character": chr(cp),
                        "unicode_name": ucd.name(chr(cp), ""),
                        "units_per_em": upm,
                        "advance_063a": old[cp],
                        "advance_063b": new[cp],
                    }
                )
    csv_write(out / "063b_advance_widths.csv", rows)


def stage_candidates(work, out, packages, roots):
    destination = work / "candidates"
    records = []
    for package in packages:
        if package["input"] not in {BASELINE, "063-glyphs", "063b-backup"}:
            continue
        package_id = package["input"]
        root = roots[package_id]
        archive = work / "downloads" / package["archive"]
        records.append(
            {
                **package,
                "role": "original_archive",
                "local_path": f"downloads/{archive.name}",
            }
        )
        patterns = {
            BASELINE: (
                "mplus-1p-regular.ttf",
                "mplus-1p-bold.ttf",
                "mplus-1m-regular.ttf",
                "mplus-1m-bold.ttf",
                "LICENSE_E",
                "LICENSE_J",
            ),
            "063b-backup": (
                "mplus-2p-regular.ttf",
                "mplus-2m-regular.ttf",
                "mplus-2m-bold.ttf",
                "LICENSE_E",
                "LICENSE_J",
            ),
            "063-glyphs": ("*.glyphs",),
        }[package_id]
        for pattern in patterns:
            (file,) = (
                p
                for p in root.rglob(pattern)
                if p.is_file() and ordinary(p.relative_to(root))
            )
            target = destination / package_id / file.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
            role = (
                "license" if file.name.lower() in LICENSE_NAMES else "original_member"
            )
            records.append(
                {
                    **package,
                    "role": role,
                    "local_path": target.relative_to(work).as_posix(),
                    "member": file.relative_to(root).as_posix(),
                    "sha256": sha256(target),
                }
            )
    csv_write(out / "candidates.csv", records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=OUTPUT / "work")
    parser.add_argument("--out", type=Path, default=OUTPUT / "results")
    parser.add_argument("--local-fonts", type=Path, default=REPO / "sourceFonts")
    args = parser.parse_args()
    work, out = args.work.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    spec = json.loads((ROOT / "inputs.json").read_text(encoding="utf-8"))
    levels = jis_levels()
    entries, packages, licenses, roots = [], [], [], {}

    def inspect(meta, root, paths):
        print(meta["input"], flush=True)
        local_licenses = []
        for rel in paths:
            file = root / rel
            if file.name.lower() in LICENSE_NAMES:
                record = {**meta, "path": rel, "sha256": sha256(file)}
                licenses.append(record)
                local_licenses.append(f"{rel}={record['sha256']}")
        for rel in paths:
            file = root / rel
            if file.suffix.lower() not in FONT_EXTENSIONS:
                continue
            cps, ivs, details = font_data(file)
            row = {
                **meta,
                "path": rel,
                **coverage(cps, levels),
                **details,
                "sha256": sha256(file),
                "license_files": ";".join(local_licenses),
            }
            entries.append((row, cps, ivs))

    def get_archive(archive):
        url = archive.get("url", MIRROR + archive["file"])
        path = work / "downloads" / archive["file"]
        fetch(url, path, archive["sha256"])
        root = work / "extracted" / archive["file"]
        extract(path, root)
        return url, root

    with ThreadPoolExecutor(max_workers=4) as pool:
        archives = list(pool.map(get_archive, spec["archives"]))
    for archive, (url, root) in zip(spec["archives"], archives, strict=True):
        meta = {
            "input": archive["id"],
            "date": archive["date"],
            "url": url,
            "distribution_license": archive["license"],
            "candidate": archive["candidate"],
        }
        packages.append(
            {**meta, "archive": archive["file"], "sha256": archive["sha256"]}
        )
        roots[archive["id"]] = root
        inspect(
            meta,
            root,
            sorted(
                p.relative_to(root).as_posix()
                for p in root.rglob("*")
                if p.is_file() and ordinary(p.relative_to(root))
            ),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        repos = dict(
            zip(
                spec["repos"],
                pool.map(lambda item: get_repo(work, *item), spec["repos"].items()),
                strict=True,
            )
        )
    for snapshot in spec["snapshots"]:
        slug = spec["repos"][snapshot["repo"]]
        root, revision, date, paths = get_snapshot(
            work, repos[snapshot["repo"]], slug, snapshot
        )
        meta = {
            "input": snapshot["id"],
            "date": date,
            "url": f"https://github.com/{slug}/tree/{revision}",
            "distribution_license": snapshot["license"],
            "candidate": snapshot["candidate"],
        }
        inspect(meta, root, paths)
        if snapshot["id"] == "googlefonts-svg-backup":
            tree = "sources/obsolete/svg.d/kanji"
            cps, count = svg_codemap(root / tree)
            row = {
                **meta,
                "path": tree,
                **coverage(cps, levels),
                "kind": "svg_codemap",
                "family": "M+ kanji sheets",
                "masters": "",
                "sha256": "",
                "codemap_files": count,
            }
            entries.append((row, cps, set()))

    if args.local_fonts.is_dir():
        paths = [
            name
            for name in ("mplus-1m-bold.ttf", "mplus-1m-regular.ttf")
            if (args.local_fonts / name).is_file()
        ]
        inspect(
            {
                "input": "utatane-local",
                "date": "",
                "url": "",
                "distribution_license": "match against 063a SHA256",
                "candidate": "local",
            },
            args.local_fonts,
            paths,
        )
    generated = work / "generated"
    if generated.is_dir():
        inspect(
            {
                "input": "glyphs-build",
                "date": "",
                "url": MIRROR + "mplus-1p-063-NO_REMOVE_OVERLAP.glyphs.zip",
                "distribution_license": "mplus (source)",
                "candidate": "experimental",
            },
            generated,
            sorted(p.name for p in generated.glob("*.otf")),
        )

    csv_write(out / "archives.csv", packages)
    csv_write(out / "font_coverage.csv", (row for row, _, _ in entries))
    csv_write(out / "license_files.csv", licenses)
    comparisons(entries, out, levels)
    audit_git(repos, spec["repos"], out)
    compare_063b_widths(roots, out)
    stage_candidates(work, out, packages, roots)
    print(f"{len(entries)} measured inputs, Unicode {ucd.unidata_version}: {out}")


if __name__ == "__main__":
    main()
