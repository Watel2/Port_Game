import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class VersionManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest_path = ROOT / "versions.json"
        cls.manifest = json.loads(cls.manifest_path.read_text(encoding="utf-8"))

    def test_manifest_schema_and_hashes_valid(self):
        self.assertEqual(self.manifest.get("schema"), 1)
        engines = self.manifest["engines"]
        self.assertRegex(engines["nxnative_studio"]["commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(engines["nxnative_legacy"]["commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(engines["nx2arm"]["revision"], r"^[0-9a-f]{40}$")
        self.assertRegex(engines["nx2arm"]["archive_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(engines["peanuts"]["source_commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(engines["peanuts"]["apk_sha256"], r"^[0-9a-f]{64}$")

    def test_studio_nxnative_pins_match_manifest(self):
        expected = self.manifest["engines"]["nxnative_studio"]["commit"]

        sys.path.insert(0, str(ROOT / "PortGameStudio"))
        try:
            from studio import build_inputs, wsm_probe
            self.assertEqual(build_inputs.UPSTREAM, expected)
            self.assertEqual(wsm_probe.COMMIT, expected)
        finally:
            sys.path.pop(0)

        studio_build = _load_module("studio_game_build_pin", ROOT / ".github/scripts/studio_game_build.py")
        self.assertEqual(studio_build.COMMIT, expected)

        reusable_text = (ROOT / ".github/workflows/reusable-ios-studio-build.yml").read_text(encoding="utf-8")
        self.assertIn(f"default: '{expected}'", reusable_text)

    def test_android_engine_pins_match_manifest(self):
        nx2arm = self.manifest["engines"]["nx2arm"]
        peanuts = self.manifest["engines"]["peanuts"]

        backend = _load_module("aps_backend_pin", ROOT / "AndroidPortStudio/backend.py")
        self.assertEqual(backend.REVISION, nx2arm["revision"])

        engine_json = json.loads((ROOT / "AndroidPortStudio/assets/engine.json").read_text(encoding="utf-8"))
        self.assertEqual(engine_json["revision"], nx2arm["revision"])
        self.assertEqual(engine_json["sha256"], nx2arm["archive_sha256"])

        sys.path.insert(0, str(ROOT / "AndroidPortStudio"))
        try:
            import peanuts_bridge
            self.assertEqual(peanuts_bridge.VERSION, peanuts["version"])
            self.assertEqual(peanuts_bridge.SOURCE, peanuts["source_commit"])
            self.assertEqual(peanuts_bridge.APK_SHA, peanuts["apk_sha256"])
        finally:
            sys.path.pop(0)

    def test_desktop_app_versions_match_manifest(self):
        apps = self.manifest["apps"]
        init_text = (ROOT / "PortGameStudio/studio/__init__.py").read_text(encoding="utf-8")
        match = re.search(r'VERSION\s*=\s*["\']([^"\']+)["\']', init_text)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), apps["port_game_studio"])

    def test_build_studio_game_delegates_to_reusable_workflow(self):
        text = (ROOT / ".github/workflows/build-studio-game.yml").read_text(encoding="utf-8")
        self.assertIn("uses: ./.github/workflows/reusable-ios-studio-build.yml", text)
        self.assertIn("secrets: inherit", text)
        for key in ("input_tag:", "manifest_sha:", "input_repo:"):
            self.assertIn(key, text)


if __name__ == "__main__":
    unittest.main()
