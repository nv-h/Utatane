"""Run with python -m unittest test.test_release_diff_report."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from analysis import release_diff_report as report


class TestReleaseDiffReport(unittest.TestCase):
    def test_same_archive_name_for_different_releases(self):
        archive_name = "Utatane.zip"
        releases = (
            ("nv-h/Utatane", "stable/v1"),
            ("nv-h/Utatane", "stable/V1"),
            ("fork/Utatane", "stable/v1"),
        )
        downloads = []

        def gh_release(*args):
            _, command, tag, _, repo, *_ = args
            marker = f"{repo}@{tag}"
            if command == "view":
                return json.dumps({"assets": [{"name": archive_name}], "body": marker})

            downloads.append(marker)
            archive = Path(args[args.index("-D") + 1]) / archive_name
            if "--skip-existing" not in args or not archive.exists():
                with zipfile.ZipFile(archive, "w") as bundle:
                    for name in report.FONTS:
                        bundle.writestr(name, marker)
            return ""

        with (
            tempfile.TemporaryDirectory() as work,
            patch.object(report, "OUT", Path(work)),
            patch.object(report, "gh", side_effect=gh_release),
        ):
            for repo, tag in (*releases, releases[0]):
                with self.subTest(repo=repo, tag=tag):
                    directory = report.fetch(repo, tag)
                    expected = f"{repo}@{tag}"
                    for name in (*report.FONTS, "notes.md"):
                        self.assertEqual(
                            (directory / name).read_text(encoding="utf-8"), expected
                        )

        self.assertEqual(downloads, [f"{repo}@{tag}" for repo, tag in releases])


if __name__ == "__main__":
    unittest.main()
