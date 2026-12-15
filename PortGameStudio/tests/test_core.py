import hashlib
import io
import json
import plistlib
import struct
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from studio import core
from studio.profiles import PROFILES, normal_inputs
from studio.storage import Store

PROFILE = PROFILES[0]


def romfs_bytes(data=b"owned-fixture"):
    index = struct.pack("<QQIHBB", 1, 0, 0, 0, 0, 0)
    return struct.pack("<8sQQQ", b"DMROMFS1", 32 + len(data), len(index), 1) + data + index


def ipa_bytes(platform=2, marker=b"", embedded=False, identity_size=99):
    result = io.BytesIO()
    app = "Payload/DmIOS.app/"
    info = {"CFBundleIdentifier": "org.nxnative." + PROFILE.id.lower(),
            "CFBundleShortVersionString": PROFILE.version, "CFBundleExecutable": "DmIOS",
            "DTPlatformName": "iphoneos", "MinimumOSVersion": "26.0", "UIFileSharingEnabled": True}
    header = struct.pack("<IiiIIIII", 0xfeedfacf, 0x100000c, 0, 2, 1, 24, 0, 0)
    build = struct.pack("<IIIIII", 0x32, 24, platform, 26 << 16, 27 << 16, 0)
    with zipfile.ZipFile(result, "w", zipfile.ZIP_STORED) as z:
        z.writestr(app + "Info.plist", plistlib.dumps(info))
        z.writestr(app + "DmIOS", header + build + marker)
        z.writestr(app + "Assets.car", b"fixture-icon")
        z.writestr(app + "romfs.id", f"DMROMFSID1 title={PROFILE.id} version={PROFILE.version} build=v{PROFILE.package} size={identity_size} index=0000000000000001")
        if embedded:
            z.writestr(app + "romfs.img", b"data")
    return result.getvalue()


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_normal_dispatch_inputs_never_enable_extras(self):
        for profile in PROFILES:
            values = normal_inputs(profile)
            for key in ("money_menu", "cheat_menu", "thai_main", "interior_trial"):
                if key in values:
                    self.assertEqual(values[key], "false")
        self.assertEqual(normal_inputs(PROFILES[3])["separate_data"], "true")

    def test_inventory_ignores_work_outputs_and_classifies_ids(self):
        for name in (f"Base [{PROFILE.id}][v0].nsp", "Update [0100B04011742800][v2228224].nsp",
                     "DLC [0100B0401174300C][v0].nsp", "backup.zip"):
            (self.root / name).write_bytes(b"source")
        work = self.root / (PROFILE.id + "-work")
        work.mkdir()
        (work / "duplicate.nsp").write_bytes(b"ignored")
        rows = core.scan_packages(self.root, PROFILE.id)
        self.assertEqual({r["kind"] for r in rows}, {"Base", "Update", "DLC"})
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(not r["verified"] for r in rows))

    def test_long_nested_paths_and_automatic_title_detection(self):
        nested = self.root / ("nested_" * 12) / ("nested_" * 12) / ("nested_" * 12)
        core.io_path(nested).mkdir(parents=True)
        path = nested / "DLC [0100AD80208A9009][v0].nsp"
        self.assertGreater(len(str(path)), 260)
        try:
            core.io_path(path).write_bytes(b"owned-dlc")
            (self.root / "Base [0100AD80208A8000][v0].nsp").write_bytes(b"owned-base")
            (self.root / "Update [0100AD80208A8800][v983040].nsp").write_bytes(b"owned-update")
            rows = core.scan_packages(self.root)
            self.assertEqual({r["kind"] for r in rows}, {"Base", "Update", "DLC"})
            self.assertEqual(len(rows), 3)
            dlc = next(r for r in rows if r["kind"] == "DLC")
            self.assertEqual(core.io_path(dlc["path"]).read_bytes(), b"owned-dlc")
            self.assertFalse(dlc["path"].startswith("\\\\?\\"))
        finally:
            core.io_path(path).unlink(missing_ok=True)
            for directory in (nested, nested.parent, nested.parent.parent):
                core.io_path(directory).rmdir()

    def test_metadata_overrides_spoofed_filename(self):
        source = self.root / "Base [0100B04011742000][v0].nsp"
        source.write_bytes(b"fixture")
        keys = self.root / "prod.keys"
        keys.write_text("fixture-not-a-key")
        row = core.scan_packages(self.root, PROFILE.id)
        with patch.object(core, "extractor", return_value="fake-extractor"), patch.object(core, "command", return_value="package 0 Base\ncontent Application 0100000000000000 0"):
            out = core.inspect_packages(self.root, keys, row, PROFILE.id, core.Context())
        self.assertEqual(out[0]["kind"], "Other")
        self.assertTrue(out[0]["verified"])

    def test_truncated_romfs_rejected_and_identity_stable(self):
        path = self.root / "RomFS.img"
        path.write_bytes(romfs_bytes())
        identity = core.image_identity(path)
        self.assertEqual(identity, core.image_identity(path))
        path.write_bytes(path.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            core.check_romfs(path)

    def test_xci_without_title_in_filename_infers_from_metadata(self):
        (self.root / "Owned game.XCI").write_bytes(b"fixture")
        keys = self.root / "prod.keys"
        keys.write_text("fixture-not-a-key")
        rows = core.scan_packages(self.root)
        self.assertEqual(rows[0]["kind"], "Unknown")
        metadata = f"package 0 Owned game.XCI\ncontent Application {PROFILE.id} 0"
        with patch.object(core, "extractor", return_value="fake"), patch.object(core, "command", return_value=metadata):
            checked = core.inspect_packages(self.root, keys, rows, "", core.Context())
        self.assertEqual((checked[0]["kind"], checked[0]["title_id"], checked[0]["container"]),
                         ("Base", PROFILE.id, "XCI"))

    def test_combined_xci_exposes_contents_and_preserves_selection_on_recheck(self):
        source = self.root / "Combined.xci"
        source.write_bytes(b"fixture")
        keys = self.root / "prod.keys"
        keys.write_text("fixture-not-a-key")
        metadata = (f"package 0 Combined.xci\ncontent Application {PROFILE.id} 0\n"
                    f"content Patch 0100B04011742800 {PROFILE.package}\n"
                    "content AddOnContent 0100B0401174300C 0\n")
        with patch.object(core, "extractor", return_value="fake"), patch.object(core, "command", return_value=metadata) as command:
            rows = core.inspect_packages(self.root, keys, core.scan_packages(self.root), "", core.Context())
            self.assertEqual([r["kind"] for r in rows], ["Base", "Update", "DLC"])
            repeated = core.inspect_packages(self.root, keys, rows, PROFILE.id, core.Context())
            self.assertEqual(len(repeated), 3)
            selected = core.inspect_packages(self.root, keys, rows, PROFILE.id, core.Context(), expand=False)
            self.assertEqual([r["kind"] for r in selected], ["Base", "Update", "DLC"])
            self.assertEqual(command.call_args.args[0].count(str(source)), 1)
            stale = [dict(rows[1], package=1)]
            with self.assertRaises(ValueError):
                core.inspect_packages(self.root, keys, stale, PROFILE.id, core.Context(), expand=False)

    def test_preparation_writes_new_complete_package_without_touching_sources(self):
        keys = self.root / "prod.keys"
        keys.write_text("fixture-not-a-key")
        base = self.root / f"Base [{PROFILE.id}][v0].nsp"
        update = self.root / "Update [0100B04011742800][v0].nsp"
        dlc = self.root / "DLC [0100B0401174300C][v0].nsp"
        for path in (base, update, dlc):
            path.write_bytes(b"unchanged-owned-source")
        rows = core.scan_packages(self.root, PROFILE.id)
        b, u, d = (next(r for r in rows if r["kind"] == k) for k in ("Base", "Update", "DLC"))
        verified = [dict(b, verified=True), dict(u, verified=True, package=PROFILE.package), dict(d, verified=True)]

        def fake_command(args, ctx, **kwargs):
            self.assertNotIn("--keys", args)
            if "--aoc" in args:
                Path(args[4]).write_bytes(romfs_bytes(b"dlc"))
            else:
                output = Path(args[4])
                (output / "ExeFS").mkdir(parents=True)
                (output / "RomFS.img").write_bytes(romfs_bytes())
                head = bytearray(96)
                head[:4] = b"NSO0"
                head[0x40:0x50] = bytes.fromhex(PROFILE.build_id)
                (output / "ExeFS/main").write_bytes(head)
                nacp = bytearray(0x4000)
                nacp[0x3060:0x3060 + len(PROFILE.version)] = PROFILE.version.encode()
                (output / "control.nacp").write_bytes(nacp)
            return "ok"

        with patch.object(core, "inspect_packages", return_value=verified), patch.object(core, "extractor", return_value="fake"), patch.object(core, "command", side_effect=fake_command):
            report = core.prepare_data(self.root, keys, PROFILE.id, b, u, [d], core.Context())
        out = Path(report["output"])
        self.assertEqual(report["package"], PROFILE.package)
        self.assertEqual(report["build_id"], PROFILE.build_id)
        self.assertTrue(report["complete"])
        self.assertTrue((out / "Documents/aoc/12.img").is_file())
        self.assertTrue((out / "report.json").is_file())
        self.assertTrue(json.loads((out / "status.json").read_text())["complete"])
        for source in (base, update, dlc):
            self.assertEqual(source.read_bytes(), b"unchanged-owned-source")

    def test_ipa_rejects_simulator_wrong_data_cheats_and_embedded_romfs(self):
        path = self.root / "fixture.ipa"
        for kwargs in ({"platform": 7}, {"marker": b"[mhr-money]"}, {"embedded": True}):
            path.write_bytes(ipa_bytes(**kwargs))
            with self.assertRaises(ValueError):
                core.validate_ipa(path, PROFILE, core.Context())
        path.write_bytes(ipa_bytes())
        with self.assertRaises(ValueError):
            core.validate_ipa(path, PROFILE, core.Context(), expected_romfs={"size": 100, "index": "0000000000000001"})

    def test_valid_ipa_remote_checksum_and_cancelled_hash(self):
        path = self.root / "fixture.ipa"
        data = ipa_bytes()
        path.write_bytes(data)
        report = core.validate_ipa(path, PROFILE, core.Context(), hashlib.sha256(data).hexdigest())
        self.assertTrue(report["remote_sha256_matched"])
        self.assertFalse(report["device_tested"])
        with self.assertRaises(ValueError):
            core.validate_ipa(path, PROFILE, core.Context(), "0" * 64)
        event = threading.Event()
        event.set()
        with self.assertRaises(core.Cancelled):
            core.sha_file(path, core.Context(cancel=event))

    def test_private_download_resumes_only_matching_receipt(self):
        data = ipa_bytes()
        pieces = [data[:len(data) // 2], data[len(data) // 2:]]
        checksum = hashlib.sha256(data).hexdigest()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                source = pieces[int(self.path.strip("/"))]
                a, b = map(int, self.headers["Range"].removeprefix("bytes=").split("-"))
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {a}-{b}/{len(source)}")
                self.send_header("Content-Length", str(b - a + 1))
                self.end_headers()
                self.wfile.write(source[a:b + 1])

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        assets = [{"id": i, "size": len(p), "name": PROFILE.filename + ".part." + suffix}
                  for i, (p, suffix) in enumerate(zip(pieces, ("aa", "ab")))]
        release = {"assets": assets + [{"id": 3, "size": 100, "name": "SHA256SUMS.txt"}], "html_url": "https://github.com/fixture/private"}

        def api(endpoint, ctx):
            return release if "/releases/tags/" in endpoint else {"private": True}

        event = threading.Event()
        ctx = core.Context(progress=lambda value, message: event.set(), cancel=event)
        try:
            with patch.object(core, "gh_json", side_effect=api), patch.object(core, "gh_path", return_value="fake"), \
                    patch.object(core.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=b"fixture-token")), \
                    patch.object(core, "read_small_asset", return_value=f"{checksum}  {PROFILE.filename}\n".encode()), \
                    patch.object(core, "private_location", side_effect=lambda storage, ident, token: (f"http://127.0.0.1:{server.server_port}/{ident}", None)):
                with self.assertRaises(core.Cancelled):
                    core.download_release("fixture/private", "tag", PROFILE, self.root, ctx)
                partial = self.root / (PROFILE.filename + ".download")
                self.assertEqual(partial.stat().st_size, len(pieces[0]))
                report = core.download_release("fixture/private", "tag", PROFILE, self.root, core.Context())
                self.assertEqual(Path(report["ipa"]).read_bytes(), data)
                self.assertTrue(report["remote_sha256_matched"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_store_retains_remote_jobs_after_restart(self):
        store = Store(self.root / "state")
        project = store.add_project("fixture", self.root, PROFILE.id)
        local = store.new_job("prepare", project)
        remote = store.new_job("build", project)
        store.update_job(remote, state="remote", payload={"run_id": 123})
        restored = Store(self.root / "state")
        self.assertEqual(restored.job(local)["state"], "interrupted")
        self.assertEqual(restored.job(remote)["payload"]["run_id"], 123)
        self.assertEqual(restored.job(remote)["state"], "remote")

    def test_repo_and_token_redaction(self):
        with self.assertRaises(ValueError):
            core.validate_repo("owner/repo/../../secrets")
        self.assertNotIn("github_pat_fixture123", core.redact("github_pat_fixture123"))


if __name__ == "__main__":
    unittest.main()
