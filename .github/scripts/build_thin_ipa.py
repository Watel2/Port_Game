import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile


GAME = "010062E01FE0C000"
VERSION = "1.2.1"
PACKAGE = "v196608"
COMMIT = "2f959ede5f1e08f10fe214e2e61933a051bdd515"
INPUT_SHA256 = "af9e0ab168815a78eecb1bf518a5d4b36093046e5b3f8313d6e5f800aecac57f"
CONTROL_SHA256 = "67bda88953f6785248b17f04a56d94aea2d3f3882981b667f251ff273b4d0c9d"
SHADER_COUNT = 19_992
SHADER_IPA_SHA256 = "3b1e939b31d376aad67a663f26d9cae91fa365e4ddc46fc657453e2c0170958a"
CHEAT_BUILD_ID = "8567df0b7dc16822b015d604bbcc846d"
CHEAT_GATES = (
    (0x5329EC, 27, "b9405800", "Set wallet on its existing reader"),
    (0x5329AC, 28, "6b09011f", "Preserve raised wallet capacity on spending"),
    (0x51440, 29, "0b080128", "Scale the battle EXP reward before accumulation"),
    (0x51DFC0, 30, "b9007e68", "Redirect HP level growth to blue stats"),
    (0x51E004, 31, "b9008268", "Redirect SP level growth to blue stats"),
    (0x51E044, 32, "b9008668", "Redirect ATK level growth to blue stats"),
    (0x51E080, 33, "b9008a68", "Redirect DEF level growth to blue stats"),
    (0x51E0BC, 34, "b9008e68", "Redirect INT level growth to blue stats"),
    (0x51E0F8, 35, "b9009268", "Redirect SPI level growth to blue stats"),
    (0x51E134, 36, "b9009668", "Redirect SPD level growth to blue stats"),
    (0x501388, 37, "79000688", "Preserve scan above cap when setting scan"),
    (0x502B24, 38, "790006a8", "Preserve scan above cap when adding scan"),
    (0x52AF90, 39, "b9000d2a", "Preserve inventory count on subtraction"),
    (0x50A714, 40, "b9006e88", "Add battle stats when accumulated EXP changes"),
)
PW4_MONEY_BUILD_ID = "033ac7a47cbe4097a9f7d5af316aa585"
PW4_MONEY_GATES = (
    (0x17ABB8, 27, "2a0003eb", "Scale Berry reward"),
    (0x17ABD8, 28, "b9001509", "Set Berry balance after reward"),
    (0x1A6124, 29, "b900152a", "Set Berry balance after purchase or preserve balance"),
    (0x1A60B4, 30, "b900190a", "Preserve upgrade coins on spending"),
)
MHR_MONEY_BUILD_ID = "c9a3dd7702075ecd90101f4555389582"
MHR_MONEY_GATES = (
    (0x5D34DF4, 27, "b9401908", "Set Zenny before menu wallet read"),
    (0x28681D8, 28, "b9401929", "Set Zenny before shop wallet read"),
)


def replace_once(path, marker, replacement):
    content = path.read_text(encoding="utf-8")
    if content.count(marker) != 1:
        raise ValueError(f"Unexpected source in {path}")
    path.write_text(content.replace(marker, replacement), encoding="utf-8")


def enable_cheat_menu(repo):
    source = Path(__file__).resolve().parents[2] / "Source"
    ios = repo / "dm/ios/Sources"
    for name in ("TimeStrangerCheatMenu.h", "TimeStrangerCheatMenu.m"):
        shutil.copyfile(source / name, ios / name)
    replace_once(repo / "dm/host/dm.h", "OBS_MAX = 27", "OBS_MAX = 41")
    replace_once(ios / "DmIOS-Bridging-Header.h", '#include "save_sync.h"',
                 '#include "save_sync.h"\n#import "TimeStrangerCheatMenu.h"')
    replace_once(ios / "GameMenu.swift", "    return items\n",
                 '    items.append(UIAction(title: "เงินเยนและ EXP") { _ in TimeStrangerShowCheatMenu() })\n    return items\n')
    profile = repo / "dm/games" / GAME / "patches.py"
    with profile.open("a", encoding="utf-8") as stream:
        stream.write(f"\nOBS = globals().get('OBS', {{}})\nOBS.setdefault({CHEAT_BUILD_ID!r}, []).extend({CHEAT_GATES!r})\n")


def enable_one_piece_money_menu(repo, profile_dir):
    source = Path(__file__).resolve().parents[2] / "Source"
    ios = repo / "dm/ios/Sources"
    for name in ("OnePieceMoneyMenu.h", "OnePieceMoneyMenu.m"):
        shutil.copyfile(source / name, ios / name)
    replace_once(repo / "dm/host/dm.h", "OBS_MAX = 27", "OBS_MAX = 31")
    replace_once(ios / "DmIOS-Bridging-Header.h", '#include "save_sync.h"',
                 '#include "save_sync.h"\n#import "OnePieceMoneyMenu.h"')
    replace_once(ios / "GameMenu.swift", "    return items\n",
                 '    items.append(UIAction(title: "สูตร One Piece") { _ in OnePieceShowMoneyMenu() })\n    return items\n')
    profile = profile_dir / "patches.py"
    if profile.exists():
        raise ValueError(f"Unexpected existing One Piece patch profile: {profile}")
    profile.write_text(
        f"OBS = {{{PW4_MONEY_BUILD_ID!r}: {PW4_MONEY_GATES!r}}}\n",
        encoding="utf-8",
    )


def enable_mhr_money_menu(repo, profile_dir):
    source = Path(__file__).resolve().parents[2] / "Source"
    ios = repo / "dm/ios/Sources"
    for name in ("MonsterHunterMoneyMenu.h", "MonsterHunterMoneyMenu.m"):
        shutil.copyfile(source / name, ios / name)
    replace_once(repo / "dm/host/dm.h", "OBS_MAX = 27", "OBS_MAX = 29")
    replace_once(ios / "DmIOS-Bridging-Header.h", '#include "save_sync.h"',
                 '#include "save_sync.h"\n#import "MonsterHunterMoneyMenu.h"')
    replace_once(ios / "GameMenu.swift", "    return items\n",
                 '    items.append(UIAction(title: "เงิน Zenny") { _ in MonsterHunterShowMoneyMenu() })\n    return items\n')
    profile = profile_dir / "patches.py"
    if profile.exists():
        raise ValueError(f"Unexpected existing MHR patch profile: {profile}")
    profile.write_text(f"OBS = {{{MHR_MONEY_BUILD_ID!r}: {MHR_MONEY_GATES!r}}}\n", encoding="utf-8")


def read_inputs(archive, destination):
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != INPUT_SHA256:
            raise ValueError("Build input archive does not match the expected SHA-256")
    with ZipFile(archive) as bundle:
        expected = {
            "title_id": GAME, "version": VERSION, "package": PACKAGE,
            "nxnative_commit": COMMIT, "shader_count": SHADER_COUNT,
        }
        if json.loads(bundle.read("build-inputs.json")) != expected:
            raise ValueError("Build input manifest does not match this workflow")
        bundle.extractall(destination)


def enable_external_romfs_identity(script):
    text = script.read_text()
    marker_check = (
        '"${DM_PYTHON:-python3}" "$DM/tools/romfs.py" "$ROMFS" "$MARKER"'
        ' || die "no RomFS at $ROMFS (missing $MARKER)"'
    )
    identity_branch = '  if [ -f "$ROMFS" ]; then\n    mkdir -p "$O"'
    if text.count(marker_check) != 1 or text.count(identity_branch) != 1:
        raise ValueError("The pinned nxnative packaging script has changed")
    text = text.replace(marker_check, '''if [ -n "${DM_EXTERNAL_ROMFS_ID:-}" ]; then
  [ "$PREPARE_XCODE" = NO ] && [ "${DM_COPY_ROMFS:-YES}" = NO ] && [ -s "$DM_EXTERNAL_ROMFS_ID" ] \
    || die "external RomFS identity requires a separate data IPA"
else
  ''' + marker_check + '\nfi')
    text = text.replace(identity_branch, '''  if [ -n "${DM_EXTERNAL_ROMFS_ID:-}" ]; then
    MAPS=("$P/romfs.id=$DM_EXTERNAL_ROMFS_ID")
    t "packing the verified external RomFS identity"
  elif [ -f "$ROMFS" ]; then
    mkdir -p "$O"''')
    script.write_text(text)


def prepare(args):
    sys.path[:0] = [str(args.repo / relative) for relative in ("scripts", "dm/games", "dm/tools")]
    upstream = importlib.import_module("build_ipa_from_nsp")
    upstream.pg = importlib.import_module("profile_guess")
    upstream.nacp = importlib.import_module("nacp")
    profiles = importlib.import_module("game")
    inputs = args.work / "input"
    read_inputs(args.archive, inputs)
    identity_path = inputs / "romfs.id"
    # The host's C reader treats a CR before LF as part of the index token.
    # Archives prepared on Windows must be canonicalized before bundle packing.
    identity_text = identity_path.read_text(encoding="ascii").strip()
    identity = upstream.romfs_image.parse_identity(identity_text)
    if (
        identity.get("title") != GAME
        or identity.get("version") != VERSION
        or identity.get("build") != PACKAGE
        or not re.fullmatch(r"[0-9a-f]{16}", identity.get("index", ""))
        or identity.get("size", 0) <= 0
    ):
        raise ValueError("RomFS identity does not match this build")
    identity_path.write_bytes((identity_text + "\n").encode("ascii"))
    if upstream.pack_dump.program_id(inputs / "exefs/main.npdm") != int(GAME, 16):
        raise ValueError("ExeFS belongs to a different title")

    game_dir = args.work / "game"
    shutil.copytree(inputs / "exefs", game_dir / "ExeFS")
    control = args.control.read_bytes()
    if hashlib.sha256(control).hexdigest() != CONTROL_SHA256:
        raise ValueError(f"Control metadata does not match the {VERSION} update")
    (game_dir / "control.nacp").write_bytes(control)
    profiles_dir = args.work / "profiles"
    derived = profiles_dir / GAME
    if args.one_piece or args.monster_hunter or args.demon_slayer:
        shutil.copytree(inputs / "profile", derived)
    else:
        profile = profiles.load(GAME)
        upstream.derive_profile(profile, derived, PACKAGE, game_dir, profile.words("modules"), nup_label=VERSION)
        for table in (inputs / "tables").glob("*.tsv"):
            shutil.copyfile(table, derived / table.name)

    os.environ.update(DM_GAME=GAME, DM_GAMES_DIR=str(profiles_dir), DM_GAMES_FIRST="1")
    env = upstream.tool_env()
    env.update(DM_PYTHON=sys.executable, DM_REWRITE_J="1")
    profile = profiles.load(GAME)
    if profile.dir.resolve() != derived.resolve():
        raise ValueError("Failed to select the derived profile")
    shader_dir = args.work / "shader"
    shutil.copytree(inputs / "shader-package", shader_dir / "pkg")
    print(f"Verified build inputs and prepared the {VERSION} profile", flush=True)
    return upstream, profile, game_dir, shader_dir, env


def verify_ipa(output, identity_path, money_menu=False, expected_shader_keys=None):
    with ZipFile(output) as bundle:
        app = "Payload/DmIOS.app/"
        names = bundle.namelist()
        if app + "Info.plist" not in names or app + "DmIOS" not in names:
            raise ValueError("The IPA does not contain the iOS application")
        packed_identity = bundle.read(app + "romfs.id")
        if b"\r" in packed_identity or not packed_identity.endswith(b"\n"):
            raise ValueError("The IPA RomFS identity must use ASCII LF line endings")
        if packed_identity != identity_path.read_bytes():
            raise ValueError("The IPA contains a different RomFS identity")
        if hashlib.sha256(bundle.read(app + "dm/control.nacp")).hexdigest() != CONTROL_SHA256:
            raise ValueError("The IPA does not contain the expected control metadata")
        info = plistlib.loads(bundle.read(app + "Info.plist"))
        if app + "Assets.car" not in names or not info.get("CFBundleIcons", {}).get("CFBundlePrimaryIcon"):
            raise ValueError("The IPA does not contain the compiled app icon")
        if any(name == app + "romfs.img" or name.startswith(app + "romfs/") for name in names):
            raise ValueError("The IPA unexpectedly contains the full game data")
        shaders = sum(name.startswith(app + "msl/") and name.endswith("_b.metallib") for name in names)
        if expected_shader_keys is not None:
            from verify_shader_inventory import verify_shader_inventory
            verify_shader_inventory(bundle, expected_shader_keys)
        elif shaders != SHADER_COUNT:
            raise ValueError(f"Expected {SHADER_COUNT} shader libraries, found {shaders}")
        if money_menu and b"[pw4-cheats]" not in bundle.read(app + "DmIOS"):
            raise ValueError("The One Piece money menu is missing from the iOS executable")
        bad = bundle.testzip()
        if bad:
            raise ValueError(f"Damaged IPA entry: {bad}")
    print("IPA verified: iOS executable, Metal libraries, and matching separate RomFS", flush=True)


def reuse_ios_shaders(ipa, destination, profile_dir):
    with ipa.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHADER_IPA_SHA256:
            raise ValueError("Previous IPA hash does not match the shader build")
    prefix = "Payload/DmIOS.app/"
    with ZipFile(ipa) as bundle:
        for member in bundle.infolist():
            if not member.filename.startswith(prefix + "msl/") or member.is_dir():
                continue
            output = destination / member.filename.removeprefix(prefix + "msl/")
            output.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(member) as src, output.open("wb") as target:
                shutil.copyfileobj(src, target)
        for filename in ("c1_full.tsv", "cb_extent.tsv"):
            (profile_dir / filename).write_bytes(bundle.read(prefix + "dm/" + filename))
    print(f"Reused the verified {VERSION} Metal libraries", flush=True)
    return destination


def build(args):
    upstream, profile, game_dir, shaders, env = prepare(args)
    if args.cheat_menu:
        enable_cheat_menu(args.repo)
    if args.money_menu:
        enable_one_piece_money_menu(args.repo, profile.dir)
    if args.mhr_money_menu:
        enable_mhr_money_menu(args.repo, profile.dir)
    if args.prepare_only:
        return
    patched = args.work / "patched"
    patched.mkdir()
    logs = args.work / "logs"
    logs.mkdir()
    xlate = args.repo / "dm/gfx/tools/dmsh_xlate_bin/dmsh_xlate"
    upstream.check_prereqs(env, xlate)
    upstream.check_metal(sys.executable, args.repo, env)
    upstream.chain_header(sys.executable, args.repo, env, logs)

    def rewrite(module):
        print(f"Rewriting {module}", flush=True)
        with (logs / f"rewrite-{module}.log").open("w") as log:
            result = subprocess.run(
                [sys.executable, str(args.repo / "dm/tools/patch_nso.py"),
                 str(game_dir / "ExeFS" / module), str(patched), module],
                stdout=log, stderr=subprocess.STDOUT, env=env,
            )
        if result.returncode:
            print((logs / f"rewrite-{module}.log").read_text(errors="replace")[-6000:], flush=True)
            result.check_returncode()

    with ThreadPoolExecutor(max_workers=3) as workers:
        list(workers.map(rewrite, profile.modules_in(game_dir / "ExeFS")))
    if args.cheat_menu:
        obs = (patched / "main.obs.tsv").read_text(encoding="utf-8").splitlines()
        for address, gate, instruction, _ in CHEAT_GATES:
            if not any(line.startswith(f"{address:#x}\t{gate}\t{instruction}\t") for line in obs):
                raise ValueError(f"Missing cheat menu gate at {address:#x}")
    if args.money_menu:
        obs = (patched / "main.obs.tsv").read_text(encoding="utf-8").splitlines()
        for address, gate, instruction, _ in PW4_MONEY_GATES:
            if not any(line.startswith(f"{address:#x}\t{gate}\t{instruction}\t") for line in obs):
                raise ValueError(f"Missing One Piece money gate at {address:#x}")
    if args.mhr_money_menu:
        obs = (patched / "main.obs.tsv").read_text(encoding="utf-8").splitlines()
        for address, gate, instruction, _ in MHR_MONEY_GATES:
            if not any(line.startswith(f"{address:#x}\t{gate}\t{instruction}\t") for line in obs):
                raise ValueError(f"Missing MHR money gate at {address:#x}")
    try:
        ios = reuse_ios_shaders(args.shader_ipa, shaders / "ios", profile.dir) if args.shader_ipa else upstream.build_shaders(
            sys.executable, args.repo, shaders, xlate, env, logs, profile,
            pull=profile.get("pso_mtl4", "off") == "on",
        )
    except upstream.BuildError:
        log = logs / "dmsh_build.log"
        if log.is_file():
            print(log.read_text(errors="replace")[-8000:], flush=True)
        raise

    pack = args.repo / "dm/ios/tools/build_ipa.sh"
    enable_external_romfs_identity(pack)
    identity = args.work / "input/romfs.id"
    config = args.work / "env.txt"
    config.write_text("" if args.one_piece or args.monster_hunter or args.demon_slayer else "DM_PREEMPT=1\n", encoding="ascii")
    env.update(
        GAME=GAME, W=str(args.work / "pack"), PATCHED=str(patched), MSL_IOS=str(ios),
        ROMFS=str(game_dir / "RomFS.img"), AOC="", GFXAPI="nvn", DM_COPY_ROMFS="NO",
        DM_EXTERNAL_ROMFS_ID=str(identity),
        DM_DISPLAY_NAME="Demon Slayer 2" if args.demon_slayer else "MONSTER HUNTER RISE" if args.monster_hunter else "ONE PIECE: PIRATE WARRIORS 4" if args.one_piece else "Digimon Story Time Stranger",
        DM_ICON=str(args.work / "input/icon.jpg"),
        DM_APP_VERSION=VERSION, DM_ENV_FILE=str(config), DM_SHADER_FILES="1",
        DM_PSO_GPUS="none", DM_LANG="en-US",
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["bash", str(pack), str(args.output)], env=env, check=True)
    expected_keys = None
    if args.demon_slayer:
        from verify_shader_inventory import shader_keys
        expected_keys = shader_keys(profile.table('shader_map.tsv').read_text())
        if len(expected_keys) != SHADER_COUNT:
            raise ValueError('Prepared shader keys do not match the declared count')
    verify_ipa(args.output, identity, money_menu=args.money_menu, expected_shader_keys=expected_keys)
    if args.mhr_money_menu:
        with ZipFile(args.output) as bundle:
            if b"[mhr-money]" not in bundle.read("Payload/DmIOS.app/DmIOS"):
                raise ValueError("The MHR money menu is missing from the executable")


def main():
    global GAME, VERSION, PACKAGE, INPUT_SHA256, CONTROL_SHA256, SHADER_COUNT, SHADER_IPA_SHA256, COMMIT
    parser = argparse.ArgumentParser()
    for name in ("repo", "archive", "control", "work", "output"):
        parser.add_argument(name, type=lambda path: Path(path).resolve())
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--cheat-menu", action="store_true")
    parser.add_argument("--money-menu", action="store_true")
    parser.add_argument("--shader-ipa", type=lambda path: Path(path).resolve())
    parser.add_argument("--one-piece", action="store_true")
    parser.add_argument("--monster-hunter", action="store_true")
    parser.add_argument("--mhr-money-menu", action="store_true")
    parser.add_argument("--demon-slayer", action="store_true")
    parser.add_argument("--expected-input-sha")
    args = parser.parse_args()
    if args.mhr_money_menu and not args.monster_hunter:
        parser.error("The MHR money menu requires --monster-hunter")
    if args.monster_hunter and (args.one_piece or args.cheat_menu or args.money_menu):
        parser.error("MHR cannot be combined with another game's options")
    if args.demon_slayer:
        if args.one_piece or args.monster_hunter or args.cheat_menu or args.money_menu or args.mhr_money_menu or args.shader_ipa:
            parser.error("Demon Slayer uses a normal build only and cannot mix other title options")
        if not re.fullmatch(r"[0-9a-f]{64}", args.expected_input_sha or ""):
            parser.error("Demon Slayer requires the preparation job's verified input SHA-256")
        GAME, VERSION, PACKAGE = "0100AD80208A8000", "1.81", "v983040"
        COMMIT = "1dae211a99e0089a096396001ecb1a65d6c11beb"
        INPUT_SHA256 = args.expected_input_sha
        CONTROL_SHA256 = "15b9214ec22b28bc9718580e0b8770d1ecbfeb873677c9915b52845adef72fee"
        with ZipFile(args.archive) as bundle:
            import json
            SHADER_COUNT = json.loads(bundle.read("build-inputs.json"))["shader_count"]
        if not isinstance(SHADER_COUNT, int) or not 1 <= SHADER_COUNT <= 500000:
            parser.error("Invalid prepared shader count")
    elif args.monster_hunter:
        GAME, VERSION, PACKAGE = "0100B04011742000", "16.0.2", "v2228224"
        INPUT_SHA256 = "6a4332ee353256bb081de853435a603ee7de075b93b5ca4c742ca3c9e2df8ef4"
        CONTROL_SHA256 = "3e917dffa0e7657c896ca96478b4835a681ccd1786139a8dc4b64976bdf71f48"
        SHADER_COUNT = 63_111
        if args.shader_ipa:
            parser.error("No verified MHR shader IPA cache is configured yet")
    elif args.one_piece:
        if args.cheat_menu:
            parser.error("The Time Stranger menu is title-specific")
        GAME, VERSION, PACKAGE = "01008FE00E2F6000", "1.8.7", "v1179648"
        INPUT_SHA256 = "752c2f6721c25b5fa21a55c9519cd9cc30b9c91f63c99b56a32f5d60e08b6dcb"
        CONTROL_SHA256 = "fdcaf8ec74570cd5bf9a070322038659f7abb4ba1bbc698d08994b0a8288cbe8"
        SHADER_COUNT = 23_250
        SHADER_IPA_SHA256 = "1f25b09795a1f145f716212edc741a1390967c292a7dfb5d3043103d7e1335b6"
    elif args.money_menu:
        parser.error("The Berry money menu is only for One Piece Pirate Warriors 4 1.8.7")
    build(args)


if __name__ == "__main__":
    main()
