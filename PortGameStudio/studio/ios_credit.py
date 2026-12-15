"""PortGameStudio wrapper around shared iOS credit badge utilities."""
import importlib.util
from pathlib import Path

DEFAULT_CREDIT = "Port by WaTel2"


def _load_shared():
    here = Path(__file__).resolve()
    for parent in here.parents:
        for candidate in (
            parent / ".github/scripts/ios_credit_badge.py",
            parent / "WorkflowScripts/ios_credit_badge.py",
            parent / "Source/WorkflowScripts/ios_credit_badge.py",
        ):
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location("portgame_ios_credit_badge", candidate)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    return None


_MOD = _load_shared()
if _MOD is not None:
    DEFAULT_CREDIT = _MOD.DEFAULT_CREDIT
    normalize_credit = _MOD.normalize_credit
    default_logo_path = _MOD.default_logo_path
    patch_launcher_swift_source = _MOD.patch_launcher_swift_source
    patch_launcher_objc_source = _MOD.patch_launcher_objc_source
    temporary_launcher_patch = _MOD.temporary_launcher_patch
    inject_credit_into_ipa = _MOD.inject_credit_into_ipa
else:
    from contextlib import contextmanager

    def normalize_credit(text):
        if text is None:
            return DEFAULT_CREDIT
        cleaned = "".join(ch for ch in str(text).strip() if ord(ch) >= 32)
        return cleaned[:64].strip()

    def default_logo_path():
        return None

    @contextmanager
    def temporary_launcher_patch(root_dir, credit=DEFAULT_CREDIT):
        yield []

    def inject_credit_into_ipa(ipa_path, credit=DEFAULT_CREDIT, logo_path=None):
        return ""
