"""Check both lockfiles against one RustSec revision and fresh crates.io index entries."""
import datetime
import json
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

LOCKS = (Path("Cargo.lock"), Path("bindings/node/Cargo.lock"))


def exceptions(release=False):
    accepted = set()
    for name, entry in tomllib.loads(Path(__file__).with_suffix(".toml").read_text()).items():
        if entry["until"] < datetime.date.today():
            message = f"{name} exception expired on {entry['until']}"
            if release:
                sys.exit(message)
            print(message, file=sys.stderr)
        accepted.update((name, entry["version"], code) for code in entry["ids"])
    return accepted


def registry(name):
    prefix = (str(len(name)) if len(name) < 3 else
              f"3/{name[0]}" if len(name) == 3 else f"{name[:2]}/{name[2:4]}")
    with urlopen(f"https://index.crates.io/{prefix}/{name}", timeout=30) as response:
        entries = [json.loads(line) for line in response]
    return name, {item["vers"]: item for item in entries}


def check(report, accepted):
    findings = report["vulnerabilities"]
    actual = {(v["package"]["name"], v["package"]["version"], v["advisory"]["id"])
              for v in findings["list"]}
    if findings["count"] != len(findings["list"]) or actual != accepted:
        sys.exit(f"unexpected or stale advisory entries: {actual ^ accepted}")
    for category, entries in report["warnings"].items():
        for entry in entries:
            print(category, entry["package"]["name"], entry["package"]["version"], file=sys.stderr)
        if category == "yanked" and entries:
            sys.exit("yanked crate")


def main():
    version = subprocess.check_output(["cargo", "audit", "-V"], text=True)
    if version.split()[-1] != "0.22.0":
        sys.exit("install cargo-audit 0.22.0")
    packages = [p for lock in LOCKS for p in tomllib.loads(lock.read_text())["package"]
                if "source" in p]
    # cargo-audit can warn and continue if it cannot check for yanks.
    with ThreadPoolExecutor(12) as pool:
        index = dict(pool.map(registry, sorted({p["name"] for p in packages})))
    for p in packages:
        entry = index[p["name"]][p["version"]]
        if entry["yanked"] or entry["cksum"] != p["checksum"]:
            sys.exit(f"yanked or changed: {p['name']} {p['version']}")
    folder = Path("ci-artifacts/advisories")
    folder.mkdir(parents=True, exist_ok=True)
    revision = None
    for lock, name in zip(LOCKS, ("core", "node")):
        command = ["cargo", "audit", "--json", "--file", str(lock)]
        if revision:
            command.append("--no-fetch")
        result = subprocess.run(command, stdout=subprocess.PIPE)
        (folder / f"{name}.json").write_bytes(result.stdout)
        report = json.loads(result.stdout)
        current = report["database"]["last-commit"]
        if revision:
            # --no-fetch omits the revision in JSON. Check the local checkout directly.
            current = subprocess.check_output(
                ["git", "-C", Path.home() / ".cargo/advisory-db", "rev-parse", "HEAD"],
                text=True).strip()
        if not current or (revision and revision != current) or result.returncode not in (0, 1):
            sys.exit("incomplete audit")
        revision = current
        check(report, exceptions())
        print(lock, revision)


if __name__ == "__main__":
    main()
