"""Build-time Option 4 Subtle Capsule Badge ('Port by WaTel2') for iOS launchers."""
from contextlib import contextmanager
import os
import plistlib
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

DEFAULT_CREDIT = "Port by WaTel2"
SWIFT_MARKER = "// PortGameStudio: DMBuildCredit"
OBJC_MARKER = "// PortGameStudio: DMBuildCredit"


def normalize_credit(text):
    if text is None:
        return DEFAULT_CREDIT
    cleaned = "".join(ch for ch in str(text).strip() if ord(ch) >= 32)
    return cleaned[:64].strip()


def patch_launcher_swift_source(text):
    if SWIFT_MARKER in text:
        return text
    header_match = re.search(r"private\s+func\s+header\s*\(\s*icon\s+size\s*:\s*CGFloat\s*\)", text)
    if not header_match:
        raise ValueError("Could not find header(icon size: CGFloat) in Launcher.swift")
    tail = text[header_match.end():]
    play_match = re.search(r"^([ \t]*)playButton\b", tail, re.MULTILINE)
    if not play_match:
        raise ValueError("Could not find playButton inside header() in Launcher.swift")
    indent = play_match.group(1)
    snippet = (
        f"{indent}{SWIFT_MARKER}\n"
        f'{indent}if let credit = info("DMBuildCredit") as? String, !credit.isEmpty {{\n'
        f"{indent}    Text(credit)\n"
        f"{indent}        .font(.caption.weight(.medium))\n"
        f"{indent}        .foregroundStyle(.secondary)\n"
        f"{indent}        .padding(.horizontal, 12)\n"
        f"{indent}        .padding(.vertical, 4)\n"
        f"{indent}        .background(Capsule().fill(.quaternary))\n"
        f"{indent}        .lineLimit(1)\n"
        f"{indent}}}\n"
    )
    insert_at = header_match.end() + play_match.start()
    return text[:insert_at] + snippet + text[insert_at:]


def patch_launcher_objc_source(text):
    if OBJC_MARKER in text:
        return text
    anchor_match = re.search(r"^([ \t]*)\[card addArrangedSubview:ver\];", text, re.MULTILINE)
    if not anchor_match:
        raise ValueError("Could not find [card addArrangedSubview:ver]; in Launcher.m")
    indent = anchor_match.group(1)
    snippet = (
        f"\n{indent}{OBJC_MARKER}\n"
        f"{indent}UIView *creditAnchor = ver;\n"
        f'{indent}id creditVal = nspb_info(@"DMBuildCredit");\n'
        f"{indent}if ([creditVal isKindOfClass:NSString.class] && [(NSString *)creditVal length] > 0) {{\n"
        f"{indent}    UIView *pill = [UIView new];\n"
        f"{indent}    pill.backgroundColor = UIColor.quaternarySystemFillColor;\n"
        f"{indent}    pill.layer.cornerRadius = 12;\n"
        f"{indent}    pill.layer.cornerCurve = kCACornerCurveContinuous;\n"
        f"{indent}    pill.clipsToBounds = YES;\n"
        f"{indent}    UILabel *creditLbl = [UILabel new];\n"
        f"{indent}    creditLbl.text = (NSString *)creditVal;\n"
        f"{indent}    creditLbl.font = [UIFont systemFontOfSize:12 weight:UIFontWeightMedium];\n"
        f"{indent}    creditLbl.textColor = UIColor.secondaryLabelColor;\n"
        f"{indent}    creditLbl.textAlignment = NSTextAlignmentCenter;\n"
        f"{indent}    creditLbl.translatesAutoresizingMaskIntoConstraints = NO;\n"
        f"{indent}    [pill addSubview:creditLbl];\n"
        f"{indent}    [NSLayoutConstraint activateConstraints:@[\n"
        f"{indent}        [creditLbl.topAnchor constraintEqualToAnchor:pill.topAnchor constant:4],\n"
        f"{indent}        [creditLbl.bottomAnchor constraintEqualToAnchor:pill.bottomAnchor constant:-4],\n"
        f"{indent}        [creditLbl.leadingAnchor constraintEqualToAnchor:pill.leadingAnchor constant:12],\n"
        f"{indent}        [creditLbl.trailingAnchor constraintEqualToAnchor:pill.trailingAnchor constant:-12],\n"
        f"{indent}    ]];\n"
        f"{indent}    [card addArrangedSubview:pill];\n"
        f"{indent}    [card setCustomSpacing:6 afterView:ver];\n"
        f"{indent}    creditAnchor = pill;\n"
        f"{indent}}}\n"
    )
    patched = text[:anchor_match.end()] + snippet + text[anchor_match.end():]
    patched = patched.replace("[card setCustomSpacing:20 afterView:ver];", "[card setCustomSpacing:20 afterView:creditAnchor];", 1)
    return patched


@contextmanager
def temporary_launcher_patch(root_dir, credit=DEFAULT_CREDIT):
    cleaned = normalize_credit(credit)
    if not cleaned or not root_dir:
        yield []
        return
    root = Path(root_dir)
    targets = [
        (root / "dm/ios/Sources/Launcher.swift", patch_launcher_swift_source),
        (root / "nspb_qt/win/ios/Launcher.m", patch_launcher_objc_source),
    ]
    backups = []
    try:
        for path, patcher in targets:
            if path.is_file():
                raw = path.read_bytes()
                st = path.stat()
                patched = patcher(raw.decode("utf-8"))
                backups.append((path, raw, st.st_atime_ns, st.st_mtime_ns))
                path.write_bytes(patched.encode("utf-8"))
        yield [str(b[0]) for b in backups]
    finally:
        for path, raw, atime_ns, mtime_ns in reversed(backups):
            try:
                path.write_bytes(raw)
                os.utime(path, ns=(atime_ns, mtime_ns))
            except OSError:
                pass


def inject_credit_into_ipa(ipa_path, credit=DEFAULT_CREDIT):
    cleaned = normalize_credit(credit)
    if not cleaned:
        return ""
    ipa = Path(ipa_path)
    tmp = ipa.with_suffix(".ipa.credit.tmp")
    try:
        with ZipFile(ipa, "r") as zin:
            plists = [n for n in zin.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n)]
            if len(plists) != 1:
                raise ValueError("IPA must contain exactly one Info.plist")
            plist_name = plists[0]
            with ZipFile(tmp, "w", compression=ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    data = zin.read(info.filename)
                    if info.filename == plist_name:
                        fmt = plistlib.FMT_BINARY if data.startswith(b"bplist00") else plistlib.FMT_XML
                        parsed = plistlib.loads(data)
                        parsed["DMBuildCredit"] = cleaned
                        data = plistlib.dumps(parsed, fmt=fmt)
                        new_info = ZipInfo(filename=info.filename, date_time=info.date_time)
                        new_info.compress_type = info.compress_type or ZIP_DEFLATED
                        new_info.external_attr = info.external_attr
                        zout.writestr(new_info, data)
                    else:
                        new_info = ZipInfo(filename=info.filename, date_time=info.date_time)
                        new_info.compress_type = info.compress_type
                        new_info.external_attr = info.external_attr
                        zout.writestr(new_info, data)
        with ZipFile(tmp, "r") as zcheck:
            if zcheck.testzip() is not None:
                raise ValueError("Credit-injected IPA failed CRC check")
        tmp.replace(ipa)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return cleaned
