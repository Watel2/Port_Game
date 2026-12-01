"""Validate shader coverage, including geometry folded into vertex layer entries."""
import json
import re


def shader_keys(table):
    return {cells[3] for line in table.splitlines()
            if len(cells := line.split('\t')) == 5 and cells[0].endswith('.bin')
            and re.fullmatch('[0-9a-f]{16}', cells[3])}


def verify_shader_inventory(bundle, expected):
    reflections, libraries = {}, {}
    for name in bundle.namelist():
        m = re.fullmatch(r'Payload/DmIOS\.app/msl/[^/]+/([0-9a-f]{16})_b\.(json|metallib)', name)
        if not m:
            continue
        target = reflections if m[2] == 'json' else libraries
        if m[1] in target:
            raise ValueError('Duplicate shader key: ' + m[1])
        target[m[1]] = name
    if set(reflections) != expected or not set(libraries) <= expected:
        raise ValueError(f'Shader coverage mismatch: expected {len(expected)}, reflections {len(reflections)}, libraries {len(libraries)}')
    folded = []
    for key in expected - set(libraries):
        meta = json.loads(bundle.read(reflections[key]))
        layer = meta.get('gs_slice')
        # dmsh_build.finish deliberately emits reflection only for this exact
        # route; the host uses the vertex shader's layer entry points instead.
        if not (meta.get('stage') == 'gs' and meta.get('key') == key + '_b'
                and meta.get('dm_ctl') == key and isinstance(layer, dict)
                and isinstance(layer.get('loc'), int) and layer['loc'] >= 0
                and layer.get('comp') in ('x', 'y', 'z', 'w')):
            raise ValueError('Missing compiled shader library without a supported geometry fold: ' + key)
        folded.append(key)
    report = dict(expected=len(expected), libraries=len(libraries), folded_geometry=sorted(folded))
    print('Verified shader coverage: ' + json.dumps(report), flush=True)
    return report
