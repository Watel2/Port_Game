"""Isolated read-only upstream capability probe. No VM, upload, survey or build."""
import ctypes.util  # required by externally loaded archive readers in the frozen EXE
import mmap
import json
import os
import stat
import sys
import time
from pathlib import Path

def _load_commit():
    default = '1dae211a99e0089a096396001ecb1a65d6c11beb'
    for parent in Path(__file__).resolve().parents:
        candidate = parent / 'versions.json'
        if candidate.is_file():
            try:
                return json.loads(candidate.read_text(encoding='utf-8')).get('engines', {}).get('nxnative_studio', {}).get('commit', default)
            except (OSError, ValueError):
                return default
    return default

COMMIT = _load_commit()


def windows_reader(romfs):
    if os.name != 'nt':
        return
    def resolve(path):
        parts = os.path.abspath(os.fsdecode(path)).replace('\\', '/').split('/')
        for i, part in enumerate(parts):
            if not part.endswith('.img'):
                continue
            image = '/'.join(parts[:i+1])
            try: info = os.stat(image)
            except OSError: continue
            if not stat.S_ISREG(info.st_mode): continue
            loaded = romfs._image(image, romfs._identity(info))
            if loaded is not None: return loaded, '/'.join(parts[i+1:])
        return None
    def readinto(self, buffer):
        import msvcrt
        msvcrt.setmode(self.fd, os.O_BINARY)
        size = min(len(buffer), max(0, self.length-self.pos))
        os.lseek(self.fd, self.start+self.pos, os.SEEK_SET)
        data = os.read(self.fd, size)
        buffer[:len(data)] = data
        self.pos += len(data)
        return len(data)
    romfs._resolve = resolve
    romfs._File.readinto = readinto


def summarize(sources, dlc, iostore=None):
    graphics = sources['graphics'][0]
    # These source paths in the pinned pipeline call build_mac_host, whose
    # architecture guard requires Apple Silicon even for an iOS-only build.
    keys = ['vk_capture', 'gl_capture', 'glslc_capture']
    if graphics == 'nvn': keys += ['oodle_packs', 'ue_legacy']
    found = {k: sources[k][1] for k in keys if sources.get(k, [False])[0]}
    if graphics == 'nvn':
        found.update({'dlc.'+k: v[1] for k,v in dlc.items() if v[0]})
    if graphics == 'nvn' and iostore and iostore.get('shader_library_count',0):
        found['ue_iostore_shader_libraries'] = 'IoStore shader libraries select decode_ue_shaders -> build_mac_host in the pinned engine; Apple Silicon is required'
    uncertain = bool(sources.get('ue_decode', [False])[0]) and not found
    return dict(status='requires_apple_silicon' if found else 'unknown' if uncertain else 'no_known_blocker',
                graphics=graphics, blockers=found,
                review_reason='Shared UE archives may use Oodle or pure LZ4/Zlib; static scan has not proved which' if uncertain else '',
                guarantee=False, note='Static detection only; build success and gameplay are not guaranteed')



def inspect_iostore(image):
    import uepak
    result=dict(shader_library_count=0,shader_count=0,group_count=0,compressed_groups=0,containers=[])
    for toc in uepak.io_tocs(str(image)):
        libs=toc.of_type(uepak.IO_SHADER_LIBRARY)
        if not libs:continue
        row=dict(path=toc.path,encrypted=bool(toc.encrypted),methods=toc.methods,libraries=[])
        result['shader_library_count']+=len(libs)
        for index in libs:
            info=dict(index=index)
            try:
                reader=uepak.R(toc.read(index))
                if reader.take('<I')!=1:raise ValueError('Unsupported IoStore shader library version')
                try:tables=uepak._io_library_tables(reader,20)
                except ValueError:
                    reader.o=4;tables=uepak._io_library_tables(reader,8)
                groups=tables[5]
                info.update(shader_count=len(tables[4]),group_count=len(groups),
                            compressed_groups=sum(stored<raw for _,_,raw,stored in groups))
                for name in ('shader_count','group_count','compressed_groups'):result[name]+=info[name]
            except (ValueError,OSError) as error:
                info['table_read_error']=str(error)
            row['libraries'].append(info)
        result['containers'].append(row)
    return result

def probe(engine, report):
    import lz4.block  # bundled dependency; used by the engine NSO reader
    start = time.monotonic()
    engine = Path(engine)
    sys.path[:0] = [str(engine/'dm/games'),str(engine/'dm/tools'),str(engine/'dm/gfx/tools')]
    import profile_guess,romfs
    windows_reader(romfs)
    output = Path(report['output'])
    exefs = output/'extract/ExeFS'
    sources = profile_guess.build_sources(exefs,output/'Documents/RomFS.img',
                                         [p.name for p in exefs.iterdir() if p.is_file()])
    dlc_images = [output/'Documents/aoc'/r['file'] for r in report.get('dlc',[])]
    dlc = profile_guess.decoder_sources(dlc_images,mains=[exefs/'main']) if dlc_images else {}
    iostore=inspect_iostore(output/'Documents/RomFS.img') if sources['graphics'][0]=='nvn' and sources.get('ue_decode',[False])[0] else {}
    return dict(summarize(sources,dlc,iostore),iostore=iostore,schema=1,engine_commit=COMMIT,sources=sources,dlc_sources=dlc,
                elapsed_seconds=round(time.monotonic()-start,3),title_id=report['title_id'],build_id=report['build_id'])


def run(engine, report_path):
    try:
        report=json.loads(Path(report_path).read_text(encoding='utf-8-sig'))
        result=probe(engine,report)
    except Exception as error:
        result=dict(schema=1,status='unknown',guarantee=False,error=type(error).__name__+': '+str(error))
    print(json.dumps(result,ensure_ascii=True),flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(run(sys.argv[1],sys.argv[2]))
