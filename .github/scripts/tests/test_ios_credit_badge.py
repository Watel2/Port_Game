import os
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ios_credit_badge as badge


class IOSCreditBadgeTests(unittest.TestCase):
    def test_patch_swift_1dae211a_and_newer_and_idempotent(self):
        swift_1dae = (
            "    private func header(icon size: CGFloat) -> some View {\n"
            "        VStack(spacing: 16) {\n"
            '            Text("Version \\((info(\\"CFBundleShortVersionString\\") as? String) ?? \\"\\")")\n'
            "                .font(.callout).foregroundStyle(.secondary)\n"
            "            playButton\n"
            "        }\n"
            "    }\n"
        )
        swift_newer = (
            "    private func header(icon size: CGFloat) -> some View {\n"
            "        VStack(spacing: 14) {\n"
            '            Text(([Self.publisher] + ["Ver. 1.0"]).compactMap { $0 }.joined(separator: " · "))\n'
            "                .font(.callout).foregroundStyle(.secondary).lineLimit(1)\n"
            "            playButton\n"
            "        }\n"
            "    }\n"
        )
        for sample in (swift_1dae, swift_newer):
            patched = badge.patch_launcher_swift_source(sample)
            self.assertIn(badge.SWIFT_MARKER, patched)
            self.assertIn('info("DMBuildCredit")', patched)
            self.assertIn("neonGrad", patched)
            self.assertIn("credit_logo", patched)
            self.assertIn("10.0/255.0", patched)
            self.assertLess(patched.index("DMBuildCredit"), patched.index("playButton"))
            self.assertEqual(badge.patch_launcher_swift_source(patched), patched)

    def test_patch_objc_launcher_and_idempotent(self):
        objc_sample = (
            "@implementation NspbLauncherVC\n"
            "    ver.font = [UIFont preferredFontForTextStyle:UIFontTextStyleCallout];\n"
            "    [card addArrangedSubview:ver];\n"
            "    [card addArrangedSubview:play];\n"
            "    [card setCustomSpacing:20 afterView:ver];\n"
        )
        patched = badge.patch_launcher_objc_source(objc_sample)
        self.assertIn(badge.OBJC_MARKER, patched)
        self.assertIn("@implementation NspbCreditPill", patched)
        self.assertIn("CAGradientLayer", patched)
        self.assertIn("colorWithPatternImage:", patched)
        self.assertIn("credit_logo", patched)
        self.assertIn('nspb_info(@"DMBuildCredit")', patched)
        self.assertIn("[card setCustomSpacing:20 afterView:creditAnchor];", patched)
        self.assertNotIn("[card setCustomSpacing:20 afterView:ver];", patched)
        self.assertEqual(badge.patch_launcher_objc_source(patched), patched)

    def test_temporary_launcher_patch_restores_on_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            swift = root / "dm/ios/Sources/Launcher.swift"
            swift.parent.mkdir(parents=True)
            original = (
                "    private func header(icon size: CGFloat) -> some View {\n"
                "        VStack {\n"
                "            playButton\n"
                "        }\n"
                "    }\n"
            )
            swift.write_text(original, encoding="utf-8")
            old_mtime = swift.stat().st_mtime_ns - 10_000_000_000
            os.utime(swift, ns=(old_mtime, old_mtime))
            before_stat = swift.stat()

            with self.assertRaises(RuntimeError):
                with badge.temporary_launcher_patch(root, "Port by WaTel2"):
                    self.assertIn("DMBuildCredit", swift.read_text(encoding="utf-8"))
                    raise RuntimeError("boom")

            self.assertEqual(swift.read_text(encoding="utf-8"), original)
            self.assertEqual(swift.stat().st_mtime_ns, before_stat.st_mtime_ns)

    def test_inject_credit_into_ipa_preserves_version_and_crc(self):
        with tempfile.TemporaryDirectory() as tmp:
            ipa = Path(tmp) / "test.ipa"
            logo = Path(tmp) / "logo.png"
            logo.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
            plist = {"CFBundleIdentifier": "org.nxnative.test", "CFBundleShortVersionString": "1.0.1"}
            with ZipFile(ipa, "w") as z:
                z.writestr("Payload/DmIOS.app/Info.plist", plistlib.dumps(plist, fmt=plistlib.FMT_XML))
                z.writestr("Payload/DmIOS.app/romfs.id", "DMROMFSID1")

            written = badge.inject_credit_into_ipa(ipa, "Port by WaTel2", logo_path=logo)
            self.assertEqual(written, "Port by WaTel2")
            with ZipFile(ipa, "r") as z:
                self.assertIsNone(z.testzip())
                parsed = plistlib.loads(z.read("Payload/DmIOS.app/Info.plist"))
                self.assertEqual(parsed["DMBuildCredit"], "Port by WaTel2")
                self.assertEqual(parsed["DMBuildCreditLogo"], "credit_logo.png")
                self.assertEqual(parsed["CFBundleShortVersionString"], "1.0.1")
                self.assertEqual(z.read("Payload/DmIOS.app/credit_logo.png"), logo.read_bytes())
                self.assertEqual(z.read("Payload/DmIOS.app/romfs.id"), b"DMROMFSID1")


if __name__ == "__main__":
    unittest.main()
