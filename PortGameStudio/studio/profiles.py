from dataclasses import dataclass, field
import re
import unicodedata


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    short: str
    version: str
    package: int
    workflow: str
    filename: str
    folder: str
    color: str
    initials: str
    inputs: dict = field(default_factory=dict)
    release_prefix: str = ""
    input_tag: str = ""
    input_asset: str = ""
    build_id: str = ""
    multi_program: bool = False
    note: str = ""


PROFILES = [
    Profile("0100B04011742000", "MONSTER HUNTER RISE", "Monster Hunter Rise", "16.0.2", 2228224,
            "build-monster-hunter-rise.yml", "MonsterHunterRise-16.0.2-unsigned.ipa",
            "MONSTER HUNTER RISE", "#426cbb", "MH", {"money_menu": "false"}, "mhr",
            "monster-hunter-rise-inputs-v2228224", "MonsterHunterRise-16.0.2-build-inputs.zip",
            "c9a3dd7702075ecd90101f4555389582"),
    Profile("010062E01FE0C000", "Digimon Story Time Stranger", "Digimon Time Stranger", "1.2.1", 196608,
            "build-studio-time-stranger.yml", "TimeStranger-1.2.1-icon-dlc-unsigned.ipa",
            "Digimin STS", "#648363", "DS", {}, "ts",
            "time-stranger-inputs-v196608-dlc", "TimeStranger-1.2.1-dlc-build-inputs.zip",
            "8567df0b7dc16822b015d604bbcc846d"),
    Profile("01008FE00E2F6000", "ONE PIECE: PIRATE WARRIORS 4", "One Piece Pirate Warriors 4", "1.8.7", 1179648,
            "build-one-piece-pw4.yml", "OnePiecePW4-1.8.7-unsigned.ipa",
            "One_Piece_Pirate_Warriors_4", "#bd7754", "OP", {"money_menu": "false"}, "pw4",
            "one-piece-pw4-inputs-v1179648", "OnePiecePW4-1.8.7-build-inputs.zip",
            "033ac7a47cbe4097a9f7d5af316aa585"),
    Profile("0100DCD01E9EE000", "LUNAR Remastered Collection", "Lunar Remastered", "1.0.3", 196608,
            "build-lunar.yml", "Lunar-1.0.3-separate-data-unsigned.ipa",
            "Luna", "#8070b4", "LU", {"separate_data": "true", "interior_trial": "false", "thai_main": "false"},
            "lunar", "lunar-1.0.3-build-inputs", "lunar-input.part.00", multi_program=True,
            note="หลายโปรแกรม: รุ่นแรกใช้ชุด Build ที่เตรียมไว้ • Remastered ยังมีประเด็นภาพดำภายในบ้าน"),
]
BY_ID = {p.id: p for p in PROFILES}


def download_filename(profile):
    """Player-facing name only; profile.filename remains the remote asset name."""
    name = unicodedata.normalize('NFKC', profile.name or profile.short or '')
    # Preserve combining vowels/tones in Thai and other Unicode game names.
    words = ''.join(c if c.isalnum() or unicodedata.category(c).startswith('M') else ' ' for c in name).split()
    stem = ''.join(w[:1].upper() + (w[1:].lower() if w.isupper() else w[1:]) for w in words)
    if not stem or name.strip().upper() == profile.id.upper():
        stem = 'Game' + profile.id
    # Keep the full Windows component within its UTF-16 limit, including version.
    stem = stem[:100]
    while len(stem.encode('utf-16-le')) > 200:
        stem = stem[:-1]
    version = re.sub(r'[^A-Za-z0-9._-]', '_', profile.version).strip(' .')[:40] or 'unknown'
    return f'{stem}-{version}-unsigned.ipa'


def normal_inputs(profile):
    """Always return new, explicitly normal-build workflow inputs."""
    values = dict(profile.inputs)
    for key in ("money_menu", "cheat_menu", "thai_main", "interior_trial"):
        if key in values:
            values[key] = "false"
    return values
