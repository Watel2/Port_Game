"""Isolated NX2Apple bridge, run only by its own external Python environment."""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def version_tuple(value):
    return tuple(int(n) for n in re.findall(r'\d+', value)[:2])


def toolchain_report(tc, engine=None):
    rows = [dict(id=p.id, name=p.name, state=p.state, detail=p.detail,
                 hint=p.hint, path=p.path, required=p.required)
            for p in tc.check_all(deep=True)]
    # The NVN shader lock requires SPIRV-Cross on Windows too. Upstream's
    # generic doctor currently labels this dependency optional.
    spirv = next((r for r in rows if r['id'] == 'spirv-cross'), None)
    if spirv is None:
        spirv = dict(id='spirv-cross', name='SPIRV-Cross', state='missing', detail='not detected',
                     hint='Install the revision pinned by engine/dm/gfx/tools/spirv_cross_bin/build.sh', path='')
        rows.append(spirv)
    spirv['required'] = True
    if engine is not None and spirv['state'] == 'ok':
        pin_file = engine / 'dm/gfx/tools/spirv_cross_bin/build.sh'
        match = re.search(r'^COMMIT=([0-9a-f]{40})', pin_file.read_text(encoding='utf-8'), re.M) if pin_file.is_file() else None
        if match:
            tool = tc.find_exe('spirv-cross')
            revision = subprocess.run([str(tool), '--revision'], capture_output=True, text=True, timeout=30,
                                      creationflags=0x08000000 if os.name == 'nt' else 0)
            if revision.returncode or match[1][:7] not in revision.stdout + revision.stderr:
                spirv.update(state='wrong', detail='SPIRV-Cross must be built from ' + match[1])
    # Current common runtime sources use APIs absent from SDK 26.x, even when a
    # minimal cross-link probe succeeds. Follow NX2Apple's selected SDK generation.
    if hasattr(tc, 'SDK_PINNED') and tc.ios_sdk():
        sdk = next((r for r in rows if r['id'] == 'ios_sdk'), None)
        actual = tc.sdk_version(tc.ios_sdk())[0]
        if sdk is not None and version_tuple(actual) < version_tuple(tc.SDK_PINNED):
            sdk.update(state='wrong', required=True,
                       detail='SDK ' + actual + ' is older than the runtime requires: ' + tc.SDK_PINNED)
    return dict(probes=rows, ready=all(r['state'] == 'ok' for r in rows if r['required']))


def generate_runtime_headers(engine, work):
    generator = engine / 'dm/tools/gen_arm32_bridges.py'
    if generator.is_file():
        target = work / 'ipa/build/ios/win/Gen/profile/arm32_bridges_gen.h'
        subprocess.run([sys.executable, str(generator), str(target)], check=True, timeout=120,
                       creationflags=0x08000000 if os.name == 'nt' else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=('check', 'setup', 'build', 'survey', 'import-metal', 'updates', 'update', 'native-updates', 'native-update'))
    ap.add_argument('--root', required=True, type=Path)
    ap.add_argument('--result', required=True, type=Path)
    ap.add_argument('--request', type=Path)
    args = ap.parse_args()
    source = args.root / 'Tools/NX2Apple/source'
    engine = source / 'engine'
    if args.action in {'native-updates', 'native-update'}:
        from native_update import inspect, apply, write
        try:
            result = inspect(args.root) if args.action == 'native-updates' else apply(args.root)
            write(args.result, result)
            return 0
        except Exception as error:
            write(args.result, dict(error=str(error)))
            return 1
    if args.action in {'updates', 'update'}:
        from nx2apple_update import inspect, apply, write
        try:
            result = inspect(source) if args.action == 'updates' else apply(args.root, Path(__file__).resolve())
            write(args.result, result)
            return 0
        except Exception as error:
            write(args.result, dict(error=str(error)))
            return 1
    sys.path.insert(0, str(source / 'frontend-qt'))
    os.environ['NSPB_REPO'] = str(engine)
    os.environ['PYTHONUNBUFFERED'] = '1'
    os.environ.setdefault('J', str(min(16, os.cpu_count() or 8)))
    from nspb_qt.win import toolchain as tc, shim
    result = {}
    try:
        if args.action == 'setup':
            from nspb_qt.win import fetch, sdk_fetch
            if not tc.llvm_dir():
                fetch.install_llvm(log=print)
            if not tc.find_exe('zstd'):
                fetch.install_zstd(log=print)
            if not tc.ios_sdk() or version_tuple(tc.sdk_version(tc.ios_sdk())[0]) < version_tuple(tc.SDK_PINNED):
                sdk = sdk_fetch.install_sdk(log=print)
                tc.save_config('ios_sdk', str(sdk))
        if args.action == 'import-metal':
            from nspb_qt.win import fetch
            request = json.loads(args.request.read_text(encoding='utf-8'))
            selected = Path(request['file'])
            if selected.suffix.lower() == '.zip':
                selected = fetch.install_metal_from_zip(selected, log=print)
            metal = tc.resolve_metal_dir(selected)
            if metal is None:
                raise RuntimeError('Choose the installed bin/metal.exe or an Apple Metal ZIP, not its installer')
            tc.save_config('metal_dir', str(metal))
        if args.action not in {'build', 'survey'}:
            os.environ.update(shim.build_env())
            result = toolchain_report(tc, engine)
        else:
            request = json.loads(args.request.read_text(encoding='utf-8'))
            for key in ('DM_CHEATS', 'DM_ROOT', 'DM_ROMFS_OVERLAY', 'DM_EXEFS_PATCHES', 'DM_FULL_ROMFS', 'DM_GAMES_DIR'):
                os.environ.pop(key, None)
            if args.action == 'build':
                generate_runtime_headers(engine, Path(request['arguments'][0]))
            import importlib.util
            from contextlib import nullcontext
            credit = request.get('credit')
            credit_mod = None
            for candidate in (Path(__file__).with_name('ios_credit.py'), args.root / '.github/scripts/ios_credit_badge.py'):
                if candidate.is_file():
                    spec = importlib.util.spec_from_file_location('worker_ios_credit', candidate)
                    credit_mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(credit_mod)
                    break
            patch_ctx = (credit_mod.temporary_launcher_patch(source / 'frontend-qt', credit)
                         if (args.action == 'build' and credit_mod is not None) else nullcontext([]))
            # Keep all upstream code and the app's frozen runtime in separate interpreters.
            from nspb_qt.win import driver
            with patch_ctx:
                code = driver.main(request['arguments'])
            if code:
                raise RuntimeError('NX2Apple build returned ' + str(code))
            if args.action == 'build' and credit_mod is not None and credit and request.get('ipa'):
                credit_mod.inject_credit_into_ipa(request['ipa'], credit, logo_path=request.get('credit_logo'))
            result = dict(ready=True, ipa=request.get('ipa'), survey_only=args.action == 'survey')
    except BaseException as error:
        if isinstance(error, SystemExit) and error.code in (None, 0):
            result = dict(ready=True)
        else:
            result = dict(ready=False, error=str(error))
            import traceback
            traceback.print_exc()
    import subprocess
    def commit(folder):
        return subprocess.run(['git', '-C', str(folder), 'rev-parse', 'HEAD'], capture_output=True,
                              text=True, creationflags=0x08000000 if os.name == 'nt' else 0).stdout.strip()
    result['engine'] = dict(upstream_pin=(source / '.upstream-ref').read_text().strip(),
                            engine_id=(engine / '.engine-id').read_text().strip()
                            if (engine / '.engine-id').is_file() else '',
                            source_commit=commit(source), engine_commit=commit(engine))
    args.result.parent.mkdir(parents=True, exist_ok=True)
    args.result.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return 1 if result.get('error') else 0


if __name__ == '__main__':
    raise SystemExit(main())
