#!/usr/bin/env python3
"""Compare the complete PyPI or TestPyPI file list against the frozen wheel hashes."""
import argparse
import json
from pathlib import Path
from urllib.request import urlopen


def verify(lines, answer):
    wheels = {f"iresiphi-0.1.0-{abi}-{abi}-manylinux_2_28_x86_64.whl" for abi in ("cp312", "cp313")}
    expected = {}
    for line in lines:
        digest, path = line.split()
        if path.endswith(".whl"):
            name = Path(path).name
            if name in expected:
                raise SystemExit("duplicate recorded wheel")
            expected[name] = digest
    actual = {item["filename"]: item["digests"]["sha256"] for item in answer["urls"]}
    if expected.keys() != wheels or actual != expected or len(answer["urls"]) != 2:
        raise SystemExit("release files or SHA-256 hashes differ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", choices=["test.pypi.org", "pypi.org"])
    parser.add_argument("record", type=Path)
    args = parser.parse_args()
    with urlopen(f"https://{args.index}/pypi/iresiphi/0.1.0/json", timeout=30) as response:
        verify(args.record.read_text().splitlines(), json.load(response))
    print("Both wheels match the record")
