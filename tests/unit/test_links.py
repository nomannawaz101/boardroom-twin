"""Only one live address may appear anywhere in the repository: boardroom-twin.vercel.app. Any
other vercel.app address (an older deployment name, a preview link) fails this test.

Scanned: every file git tracks or would track (ignored files such as .env.local, .venv and
node_modules are not part of the repository and are not read)."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIVE = "boardroom-twin.vercel.app"
SUFFIX = ".vercel.app"
HOST_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")


def repository_files() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [ROOT / f for f in listed if (ROOT / f).is_file()]


def addresses(text: str) -> list[str]:
    """Every "<host>.vercel.app" in the text: each suffix found, then its host read backwards
    (linear, so large files stay fast). A bare ".vercel.app" with no host is not an address."""
    found = []
    at = text.find(SUFFIX)
    while at != -1:
        start = at
        while start > 0 and text[start - 1] in HOST_CHARS:
            start -= 1
        if start < at:
            found.append(text[start : at + len(SUFFIX)])
        at = text.find(SUFFIX, at + len(SUFFIX))
    return found


def test_only_the_live_address_appears() -> None:
    hits = []
    for path in repository_files():
        raw = path.read_bytes()
        if SUFFIX.encode() not in raw:
            continue
        for found in addresses(raw.decode("utf-8", errors="ignore")):
            if found.lower() != LIVE:
                hits.append(f"{path.relative_to(ROOT)}: {found}")
    assert hits == [], "\n".join(hits)


def test_the_live_address_is_where_people_look() -> None:
    assert f"https://{LIVE}" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"https://{LIVE}" in (ROOT / "docs" / "final-round.md").read_text(encoding="utf-8")


def test_the_scan_catches_other_addresses() -> None:
    # Built from parts, so no other address is ever written in the repository.
    for host in ("boardroom-twin" + "-two", "boardroom-twin" + "-personal-6589", "x"):
        assert addresses(f"see https://{host}{SUFFIX}/api") == [host + SUFFIX]
    assert addresses("a short `.vercel.app` name") == []
    assert addresses(f"https://{LIVE}") == [LIVE]
