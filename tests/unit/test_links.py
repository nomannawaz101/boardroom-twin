"""Only one live address may appear anywhere in the repository: boardroom-twin.vercel.app. Any
other vercel.app address (an older deployment name, a preview link) fails this test.

Scanned: every file git tracks or would track (ignored files such as .env.local, .venv and
node_modules are not part of the repository and are not read)."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIVE = "boardroom-twin.vercel.app"
ADDRESS = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.vercel\.app", re.IGNORECASE)


def repository_files() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [ROOT / f for f in listed if (ROOT / f).is_file()]


def test_only_the_live_address_appears() -> None:
    hits = []
    for path in repository_files():
        text = path.read_bytes().decode("utf-8", errors="ignore")
        for found in ADDRESS.findall(text):
            if found.lower() != LIVE:
                hits.append(f"{path.relative_to(ROOT)}: {found}")
    assert hits == [], "\n".join(hits)


def test_the_live_address_is_where_people_look() -> None:
    assert f"https://{LIVE}" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"https://{LIVE}" in (ROOT / "docs" / "final-round.md").read_text(encoding="utf-8")


def test_the_pattern_catches_other_addresses() -> None:
    for other in (
        "boardroom-twin-two.vercel.app",
        "boardroom-twin-personal-6589.vercel.app",
        "x.vercel.app",
    ):
        assert ADDRESS.findall(f"see https://{other}/api") == [other]
    assert ADDRESS.findall("a short `.vercel.app` name") == []
