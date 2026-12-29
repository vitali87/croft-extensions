#!/usr/bin/env python3
"""List the extension programs of a croft release in this repository.

    update-payloads.py <croft tag>        e.g. update-payloads.py v0.2.364

croft's release workflow builds the programs, and attaches their archives and an
extensions.json with each one's url, size and sha256. This checks the signature
of the release's SHA256SUMS (needs `cosign`) and the sum of extensions.json in
it, then writes extensions/<id>/extension.toml, as it was at that tag, and
extensions/<id>/payloads.json. Commit both: build-index.py signs what they say.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
from pathlib import Path

CROFT = "vitali87/croft"
SUMS, BUNDLE, LISTED = "SHA256SUMS", "SHA256SUMS.sigstore.json", "extensions.json"


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as answer:
        return answer.read()


def sum_of(sums: str, name: str) -> str:
    found = [line.split()[0] for line in sums.splitlines() if line.split()[1:] in ([name], [f"*{name}"])]
    if len(found) != 1:
        sys.exit(f"SHA256SUMS names {name} {len(found)} times, expected once")
    return found[0]


def signed_list(tag: str, folder: Path) -> dict:
    """The release's extensions.json, once its signature has been checked."""
    for name in (SUMS, BUNDLE, LISTED):
        (folder / name).write_bytes(fetch(f"https://github.com/{CROFT}/releases/download/{tag}/{name}"))
    identity = f"https://github.com/{CROFT}/.github/workflows/release.yml@refs/tags/{tag}"
    subprocess.run(
        ["cosign", "verify-blob", "--bundle", BUNDLE, "--certificate-identity", identity,
         "--certificate-oidc-issuer", "https://token.actions.githubusercontent.com", SUMS],
        cwd=folder, check=True,
    )  # fmt: skip
    listed = (folder / LISTED).read_bytes()
    if hashlib.sha256(listed).hexdigest() != sum_of((folder / SUMS).read_text(), LISTED):
        sys.exit(f"{LISTED} is not the file that {SUMS} was signed with")
    return json.loads(listed)


def main() -> None:
    if len(sys.argv) != 2 or not re.fullmatch(r"v\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit(__doc__)
    tag = sys.argv[1]
    root = Path(__file__).resolve().parents[1] / "extensions"
    with tempfile.TemporaryDirectory() as folder:
        extensions = signed_list(tag, Path(folder))
    for ext_id, entry in sorted(extensions.items()):
        if not re.fullmatch(r"[a-z0-9-]+", ext_id):
            sys.exit(f"not an extension's id: {ext_id!r}")
        source = f"https://raw.githubusercontent.com/{CROFT}/{tag}/extensions/{ext_id}/extension.toml"
        manifest = fetch(source)
        version = tomllib.loads(manifest.decode("utf-8"))["version"]
        if version != entry["version"]:
            sys.exit(f"{ext_id}: the program is {entry['version']}, its manifest {version}")
        (root / ext_id).mkdir(exist_ok=True)
        (root / ext_id / "extension.toml").write_bytes(manifest)
        text = json.dumps(entry, indent=2, sort_keys=True) + "\n"
        (root / ext_id / "payloads.json").write_text(text, encoding="utf-8")
        print(f"{ext_id} {version} from {tag}")


if __name__ == "__main__":
    main()
