"""Guest entry point for Studio WSM jobs, using the provisioned Intel toolchain."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace


def prepare_build_work(work):
    # The immutable original manifest and extracted inputs remain at the job root
    # for independent PC delivery verification.
    build_work = work / 'build'
    if build_work.is_symlink():
        raise ValueError('Invalid build workspace')
    build_work.mkdir(exist_ok=True)
    shutil.copyfile(work / 'build-manifest.json', build_work / 'build-manifest.json')
    extract = build_work / 'extract'
    if not extract.exists():
        extract.symlink_to(work / 'extract', target_is_directory=True)
    if extract.resolve() != (work / 'extract').resolve():
        raise ValueError('Build inputs point outside this job')
    return build_work


def preflight():
    base = Path('/Users/wsm/PortGameBuild')
    repo = base / 'nxnative'
    head = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    if head != '1dae211a99e0089a096396001ecb1a65d6c11beb':
        raise RuntimeError('WSM source commit does not match the supported toolchain')
    for file, marker in [('dm/ios/Sources/DmGamepad.m', 'objc_msgSend'), ('dm/gfx/nvn/nvn_mtl.m', 'DmMTL4FXTemporalScalerSDK27')]:
        if marker not in (repo / file).read_text():
            raise RuntimeError('WSM Xcode 26 compatibility patch missing: ' + file)
    version = subprocess.check_output(['xcodebuild', '-version'], text=True)
    if not version.startswith('Xcode 26.6\n'):
        raise RuntimeError('WSM requires the provisioned Xcode 26.6')
    print(json.dumps(dict(ready=True, experimental=True, xcode=version, commit=head)), flush=True)


def main():
    preflight()
    if sys.argv[1:] == ['--check']:
        return
    work = Path(sys.argv[1])
    if work.parent != Path('/Users/Shared/PortGameStudio') or not re.fullmatch(r'01[0-9A-F]{14}-[0-9a-f]{12}', work.name) or work.is_symlink():
        raise ValueError('Invalid managed workspace')
    slug = sys.argv[2]
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,50}', slug):
        raise ValueError('Invalid output name')
    base = Path('/Users/wsm/PortGameBuild')
    sys.path.insert(0, str(base))
    import studio_game_build as pipeline
    repo = base / 'nxnative'
    xcode = subprocess.check_output(['xcodebuild', '-version'], text=True)
    if not xcode.startswith('Xcode 26.6\n'):
        raise RuntimeError('This experimental WSM driver requires the provisioned Xcode 26.6')
    os.environ['DM_ALLOW_OTHER_METAL'] = '1'
    output = work / 'output-wsm-experimental'
    build_work = prepare_build_work(work)
    pipeline.build(SimpleNamespace(repo=repo, work=build_work, output=output, json_progress=True, local_inputs=True))
    manifest = json.loads((work / 'build-manifest.json').read_text())
    report_path = output / 'verification.json'
    report = json.loads(report_path.read_text())
    old = output / report['file']
    name = f"{slug}-{manifest['version']}-WSM-experimental-unsigned.ipa"
    old.rename(output / name)
    report.update(file=name, experimental=True, device_tested=False, builder='WSM Xcode 26.6', xcode=xcode)
    report_path.write_text(json.dumps(report, indent=2))
    patch = subprocess.check_output(['git', '-C', str(repo), 'diff', '--', 'dm/ios/Sources/DmGamepad.m', 'dm/gfx/nvn/nvn_mtl.m'])
    (output / 'xcode26-sdk-compat.patch').write_bytes(patch)


if __name__ == '__main__':
    main()
