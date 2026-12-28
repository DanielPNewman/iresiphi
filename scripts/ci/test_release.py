"""Reject incomplete local evidence and mismatched index responses."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import advisories
import qualify

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "release"))
from check_index import verify


class Release(unittest.TestCase):
    def test_wrong_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            evidence = Path(folder) / ("a" * 40)
            evidence.mkdir()
            (evidence / "summary.txt").write_text("commit " + "b" * 40 + "\n")
            with self.assertRaisesRegex(SystemExit, "commit differ"):
                qualify.summary(evidence)

    def test_quickstart(self):
        for outcomes in ({}, {"python_quickstart.Quickstart.test_the_guide_shows_exactly_what_it_prints": "skipped"}):
            with self.assertRaises(SystemExit):
                qualify.require_quickstart(outcomes, "cp312")

    def test_expiry(self):
        with patch.object(Path, "read_text", return_value="[example]\nuntil=2000-01-01"):
            with self.assertRaisesRegex(SystemExit, "expired"):
                advisories.exceptions(release=True)

    def test_index(self):
        files = [{"filename": f"iresiphi-0.1.0-{abi}-{abi}-manylinux_2_28_x86_64.whl",
                  "digests": {"sha256": digit * 64}} for abi, digit in (("cp312", "1"), ("cp313", "2"))]
        lines = [f"{item['digests']['sha256']}  dist/{item['filename']}" for item in files]
        verify(lines, {"urls": files})
        for broken in (files[:1], files + [dict(files[0], filename="extra")],
                       [files[0], dict(files[1], digests={"sha256": "3" * 64})]):
            with self.assertRaises(SystemExit):
                verify(lines, {"urls": broken})


if __name__ == "__main__":
    unittest.main()
