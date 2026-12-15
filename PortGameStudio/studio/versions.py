"""Load pinned engine and application versions from the repository versions.json manifest."""
import json
import sys
from pathlib import Path

DEFAULT_NXNATIVE_STUDIO = "1dae211a99e0089a096396001ecb1a65d6c11beb"


def load_manifest():
    anchors = [Path(__file__).resolve()]
    if getattr(sys, "frozen", False):
        anchors.append(Path(sys.executable).resolve())
    for anchor in anchors:
        for parent in anchor.parents:
            for candidate in (parent / "versions.json", parent / "Source/versions.json"):
                if candidate.is_file():
                    try:
                        return json.loads(candidate.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        return {}
    return {}


def nxnative_studio_commit():
    return (
        load_manifest()
        .get("engines", {})
        .get("nxnative_studio", {})
        .get("commit", DEFAULT_NXNATIVE_STUDIO)
    )
