"""Build-time Option B Neon Dark Pill ('Port by WaTel2' + winged-W logo) for iOS launchers."""
from contextlib import contextmanager
import os
import plistlib
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

DEFAULT_CREDIT = "Port by WaTel2"
SWIFT_MARKER = "// PortGameStudio: DMBuildCredit"
OBJC_MARKER = "// PortGameStudio: DMBuildCredit"
LOGO_RESOURCE = "credit_logo.png"
MAX_LOGO_BYTES = 512 * 1024


def normalize_credit(text):
    if text is None:
        return DEFAULT_CREDIT
    cleaned = "".join(ch for ch in str(text).strip() if ord(ch) >= 32)
    return cleaned[:64].strip()


def default_logo_path():
    here = Path(__file__).resolve()
    for parent in here.parents:
        for candidate in (
            parent / "PortGameStudio/assets/credit_logo.png",
            parent / "assets/credit_logo.png",
            parent / "Source/assets/credit_logo.png",
        ):
            if candidate.is_file():
                return candidate
    return None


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
        f"{indent}    let neonGrad = LinearGradient(\n"
        f"{indent}        colors: [\n"
        f"{indent}            Color(red: 56.0/255.0, green: 232.0/255.0, blue: 1.0),\n"
        f"{indent}            Color(red: 153.0/255.0, green: 140.0/255.0, blue: 1.0),\n"
        f"{indent}            Color(red: 1.0, green: 62.0/255.0, blue: 157.0/255.0)\n"
        f"{indent}        ],\n"
        f"{indent}        startPoint: .leading,\n"
        f"{indent}        endPoint: .trailing\n"
        f"{indent}    )\n"
        f"{indent}    HStack(spacing: 7) {{\n"
        f'{indent}        if let logoPath = Bundle.main.path(forResource: "credit_logo", ofType: "png"),\n'
        f"{indent}           let logoImg = UIImage(contentsOfFile: logoPath) {{\n"
        f"{indent}            Image(uiImage: logoImg)\n"
        f"{indent}                .resizable()\n"
        f"{indent}                .scaledToFit()\n"
        f"{indent}                .frame(width: 28, height: 20)\n"
        f"{indent}        }}\n"
        f"{indent}        Text(credit)\n"
        f"{indent}            .font(.system(size: 12.5, weight: .semibold))\n"
        f"{indent}            .foregroundStyle(neonGrad)\n"
        f"{indent}            .lineLimit(1)\n"
        f"{indent}    }}\n"
        f"{indent}    .padding(.horizontal, 12)\n"
        f"{indent}    .padding(.vertical, 6)\n"
        f"{indent}    .background(\n"
        f"{indent}        Capsule()\n"
        f"{indent}            .fill(Color(red: 10.0/255.0, green: 12.0/255.0, blue: 24.0/255.0))\n"
        f"{indent}    )\n"
        f"{indent}    .overlay(\n"
        f"{indent}        Capsule()\n"
        f"{indent}            .strokeBorder(neonGrad.opacity(0.85), lineWidth: 1.1)\n"
        f"{indent}    )\n"
        f"{indent}}}\n"
    )
    insert_at = header_match.end() + play_match.start()
    return text[:insert_at] + snippet + text[insert_at:]


_OBJC_PILL_CLASS = """// PortGameStudio: DMBuildCredit Pill Class
@interface NspbCreditPill : UIView
@property (nonatomic, strong) UILabel *titleLabel;
@property (nonatomic, strong) UIImageView *logoView;
@property (nonatomic, strong) CAGradientLayer *borderGrad;
@property (nonatomic, strong) CAShapeLayer *borderMask;
- (instancetype)initWithCredit:(NSString *)credit logo:(UIImage *)logo;
@end

@implementation NspbCreditPill
- (instancetype)initWithCredit:(NSString *)credit logo:(UIImage *)logo {
    self = [super initWithFrame:CGRectZero];
    if (self) {
        self.backgroundColor = [UIColor colorWithRed:10.0/255.0 green:12.0/255.0 blue:24.0/255.0 alpha:1.0];
        self.clipsToBounds = YES;
        _borderGrad = [CAGradientLayer layer];
        _borderGrad.colors = @[
            (id)[UIColor colorWithRed:56.0/255.0 green:232.0/255.0 blue:1.0 alpha:0.9].CGColor,
            (id)[UIColor colorWithRed:153.0/255.0 green:140.0/255.0 blue:1.0 alpha:0.9].CGColor,
            (id)[UIColor colorWithRed:1.0 green:62.0/255.0 blue:157.0/255.0 alpha:0.9].CGColor,
        ];
        _borderGrad.startPoint = CGPointMake(0.0, 0.5);
        _borderGrad.endPoint = CGPointMake(1.0, 0.5);
        _borderMask = [CAShapeLayer layer];
        _borderMask.fillColor = UIColor.clearColor.CGColor;
        _borderMask.strokeColor = UIColor.whiteColor.CGColor;
        _borderMask.lineWidth = 1.2;
        _borderGrad.mask = _borderMask;
        [self.layer addSublayer:_borderGrad];

        UIStackView *row = [UIStackView new];
        row.axis = UILayoutConstraintAxisHorizontal;
        row.alignment = UIStackViewAlignmentCenter;
        row.spacing = 7;
        row.translatesAutoresizingMaskIntoConstraints = NO;
        if (logo) {
            _logoView = [[UIImageView alloc] initWithImage:logo];
            _logoView.contentMode = UIViewContentModeScaleAspectFit;
            [_logoView.widthAnchor constraintEqualToConstant:28].active = YES;
            [_logoView.heightAnchor constraintEqualToConstant:20].active = YES;
            [row addArrangedSubview:_logoView];
        }
        _titleLabel = [UILabel new];
        _titleLabel.text = credit;
        _titleLabel.font = [UIFont systemFontOfSize:12.5 weight:UIFontWeightSemibold];
        _titleLabel.textColor = [UIColor colorWithRed:56.0/255.0 green:232.0/255.0 blue:1.0 alpha:1.0];
        _titleLabel.lineBreakMode = NSLineBreakByTruncatingTail;
        [row addArrangedSubview:_titleLabel];

        [self addSubview:row];
        [NSLayoutConstraint activateConstraints:@[
            [row.topAnchor constraintEqualToAnchor:self.topAnchor constant:6],
            [row.bottomAnchor constraintEqualToAnchor:self.bottomAnchor constant:-6],
            [row.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:12],
            [row.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-12],
        ]];
    }
    return self;
}

- (void)layoutSubviews {
    [super layoutSubviews];
    CGRect b = self.bounds;
    if (b.size.width <= 0 || b.size.height <= 0) return;
    self.layer.cornerRadius = b.size.height * 0.5;
    _borderGrad.frame = b;
    _borderMask.path = [UIBezierPath bezierPathWithRoundedRect:CGRectInset(b, 0.6, 0.6) cornerRadius:(b.size.height * 0.5 - 0.6)].CGPath;
    CGSize ts = _titleLabel.bounds.size;
    if (ts.width > 1 && ts.height > 1) {
        UIGraphicsImageRenderer *renderer = [[UIGraphicsImageRenderer alloc] initWithSize:ts];
        UIImage *gradImg = [renderer imageWithActions:^(UIGraphicsImageRendererContext *ctx) {
            NSArray *colors = @[
                (id)[UIColor colorWithRed:56.0/255.0 green:232.0/255.0 blue:1.0 alpha:1.0].CGColor,
                (id)[UIColor colorWithRed:153.0/255.0 green:140.0/255.0 blue:1.0 alpha:1.0].CGColor,
                (id)[UIColor colorWithRed:1.0 green:62.0/255.0 blue:157.0/255.0 alpha:1.0].CGColor,
            ];
            CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
            CGGradientRef g = CGGradientCreateWithColors(cs, (__bridge CFArrayRef)colors, NULL);
            CGContextDrawLinearGradient(ctx.CGContext, g, CGPointMake(0, ts.height * 0.5), CGPointMake(ts.width, ts.height * 0.5), 0);
            CGGradientRelease(g);
            CGColorSpaceRelease(cs);
        }];
        _titleLabel.textColor = [UIColor colorWithPatternImage:gradImg];
    }
}
@end
"""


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
        f'{indent}    NSString *logoPath = [NSBundle.mainBundle pathForResource:@"credit_logo" ofType:@"png"];\n'
        f"{indent}    UIImage *logoImg = logoPath ? [UIImage imageWithContentsOfFile:logoPath] : nil;\n"
        f"{indent}    NspbCreditPill *pill = [[NspbCreditPill alloc] initWithCredit:(NSString *)creditVal logo:logoImg];\n"
        f"{indent}    [card addArrangedSubview:pill];\n"
        f"{indent}    [card setCustomSpacing:8 afterView:ver];\n"
        f"{indent}    creditAnchor = pill;\n"
        f"{indent}}}\n"
    )
    patched = text[:anchor_match.end()] + snippet + text[anchor_match.end():]
    patched = patched.replace("[card setCustomSpacing:20 afterView:ver];", "[card setCustomSpacing:20 afterView:creditAnchor];", 1)
    impl_marker = "@implementation NspbLauncherVC"
    if impl_marker in patched:
        patched = patched.replace(impl_marker, _OBJC_PILL_CLASS + "\n" + impl_marker, 1)
    else:
        patched = _OBJC_PILL_CLASS + "\n" + patched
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


def _resolve_logo(logo_path):
    if logo_path is None:
        return default_logo_path()
    text = str(logo_path).strip()
    if not text:
        return None
    p = Path(text)
    if p.is_file() and p.stat().st_size <= MAX_LOGO_BYTES:
        return p
    return None


def inject_credit_into_ipa(ipa_path, credit=DEFAULT_CREDIT, logo_path=None):
    cleaned = normalize_credit(credit)
    if not cleaned:
        return ""
    logo = _resolve_logo(logo_path)
    ipa = Path(ipa_path)
    tmp = ipa.with_suffix(".ipa.credit.tmp")
    try:
        with ZipFile(ipa, "r") as zin:
            plists = [n for n in zin.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n)]
            if len(plists) != 1:
                raise ValueError("IPA must contain exactly one Info.plist")
            plist_name = plists[0]
            app_dir = plist_name.rsplit("/", 1)[0] + "/"
            logo_entry = app_dir + LOGO_RESOURCE
            plist_date_time = zin.getinfo(plist_name).date_time
            with ZipFile(tmp, "w", compression=ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    if logo is not None and info.filename == logo_entry:
                        continue
                    new_info = ZipInfo(filename=info.filename, date_time=info.date_time)
                    new_info.compress_type = (info.compress_type or ZIP_DEFLATED) if info.filename == plist_name else info.compress_type
                    new_info.create_system = info.create_system
                    new_info.external_attr = info.external_attr
                    new_info.internal_attr = info.internal_attr
                    new_info.flag_bits = info.flag_bits
                    if info.is_dir():
                        zout.writestr(new_info, b"")
                    else:
                        data = zin.read(info.filename)
                        if info.filename == plist_name:
                            fmt = plistlib.FMT_BINARY if data.startswith(b"bplist00") else plistlib.FMT_XML
                            parsed = plistlib.loads(data)
                            parsed["DMBuildCredit"] = cleaned
                            if logo is not None:
                                parsed["DMBuildCreditLogo"] = LOGO_RESOURCE
                            data = plistlib.dumps(parsed, fmt=fmt)
                        zout.writestr(new_info, data)
                if logo is not None:
                    logo_info = ZipInfo(filename=logo_entry, date_time=plist_date_time)
                    logo_info.compress_type = ZIP_DEFLATED
                    logo_info.create_system = 3
                    logo_info.external_attr = 0o100644 << 16
                    zout.writestr(logo_info, logo.read_bytes())
        with ZipFile(tmp, "r") as zcheck:
            if zcheck.testzip() is not None:
                raise ValueError("Credit-injected IPA failed CRC check")
        tmp.replace(ipa)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return cleaned
