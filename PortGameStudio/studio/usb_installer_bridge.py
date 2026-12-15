"""Bridge to launch standalone USBAppInstaller with an IPA preloaded."""
import re
import subprocess
from pathlib import Path


def _semver_key(name):
    nums = [int(n) for n in re.findall(r'\d+', name)]
    return tuple(nums) if nums else (0,)


def find_usb_installer(configured_path=''):
    """Locate USBAppInstaller.exe (configured path, highest Releases v*, or Start-USBInstaller.cmd)."""
    raw = (configured_path or '').strip()
    if raw:
        cand = Path(raw)
        if cand.is_file():
            return cand
    base = Path.home() / 'Desktop/Install_IOS'
    rel_root = base / 'Releases/USBAppInstaller'
    if rel_root.is_dir():
        versions = sorted(
            [d for d in rel_root.iterdir() if d.is_dir() and d.name.startswith('v')],
            key=lambda d: _semver_key(d.name),
            reverse=True,
        )
        for ver_dir in versions:
            exe = ver_dir / 'USBAppInstaller/USBAppInstaller.exe'
            if exe.is_file():
                return exe
    cmd = base / 'Start-USBInstaller.cmd'
    if cmd.is_file():
        return cmd
    return None


def find_ipa_in_payload(payload):
    """Find the most relevant .ipa file from a build/report payload dict."""
    if not isinstance(payload, dict):
        return None
    direct = (payload.get('ipa') or '').strip()
    if direct:
        p = Path(direct)
        if p.is_file():
            return p
    out_dir = (payload.get('output') or '').strip()
    if out_dir:
        d = Path(out_dir)
        if d.is_dir():
            ipas = sorted(
                [p for p in d.glob('*.ipa') if p.is_file()],
                key=lambda p: (p.name.endswith('-TH-unsigned.ipa'), p.stat().st_mtime),
                reverse=True,
            )
            if ipas:
                return ipas[0]
    return None


def build_launch_command(installer_path, ipa_path=None, sign_mode=True):
    installer = Path(installer_path)
    if installer.suffix.lower() in {'.cmd', '.bat'}:
        cmd = ['cmd', '/c', str(installer)]
    else:
        cmd = [str(installer)]
    if ipa_path:
        cmd += ['--ipa', str(ipa_path)]
        if sign_mode:
            cmd.append('--sign')
    return cmd


def launch_usb_installer(ipa_path=None, configured_path='', sign_mode=True, popen=subprocess.Popen):
    installer = find_usb_installer(configured_path)
    if installer is None:
        raise FileNotFoundError('ไม่พบ USBAppInstaller — ตั้งค่าพาธในหน้า Settings ก่อน')
    cmd = build_launch_command(installer, ipa_path=ipa_path, sign_mode=sign_mode)
    popen(cmd, cwd=str(installer.parent))
    return {
        'installer': str(installer),
        'ipa': str(ipa_path) if ipa_path else '',
        'command': cmd,
    }
