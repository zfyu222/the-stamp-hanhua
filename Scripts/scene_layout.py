"""Constrain localized long text to the original puzzle and document panels."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import UnityPy
from PIL import ImageFont

from extract import PROJECT, ROOT, load_game

CLUE = re.compile(r'/Cutscenes/line[^/]+/Text/MemoryPhrase$')
DOCUMENT = re.compile(r'/(?:Cutscenes/docsHome/[^/]+|Cutscenes/interl[^/]*|VAULT/TABORT_screenshot5)/text/MemoryPhrase$')
FONT = ROOT / 'Tools/Fonts/NotoSC/NotoSerifSC-variable.ttf'


def layout_kind(path):
    if CLUE.search(path):
        return 'clue'
    if DOCUMENT.search(path):
        return 'document'
    return None


def apply_layout(environment, changed=None):
    """Apply only to mapped MemoryPhrase fields and their own RectTransforms."""
    context = json.loads((PROJECT / 'the-stamp_text.context.json').read_text(encoding='utf-8'))
    scene = next(asset for asset in environment.files.values() if Path(asset.name).name == 'level1')
    fonts = {}
    report = []
    for entry in context.values():
        path = entry.get('note', '').partition('场景对象 ')[2]
        kind = layout_kind(path)
        if not kind:
            continue
        file, key = entry['resource'].split('#')
        ident, field = key.split('/')
        if (file, field) != ('level1', 'm_text'):
            raise ValueError(f'Unexpected layout locator: {entry["resource"]}')
        ident = int(ident)
        obj = scene.objects[ident]
        data = changed[file, ident] if changed is not None else obj.read_typetree()
        if not re.search(r'[\u3400-\u9fff]', data['m_text']):
            continue
        go = obj.parse_monobehaviour_head().m_GameObject.deref_parse_as_object()
        rect = next(component.component.deref() for component in go.m_Component
                    if component.component.deref().type.name == 'RectTransform')
        box = rect.read_typetree()
        size = box['m_SizeDelta']
        if go.m_Name != 'MemoryPhrase' or not data['m_enableWordWrapping'] or data['m_enableAutoSizing']:
            raise ValueError(f'Unexpected original layout: {entry["resource"]}')
        before = (size['x'], size['y'], data['m_fontSize'], data['m_lineSpacing'])
        limit = 26.0 if kind == 'clue' else data['m_fontSize'] * 0.95
        minimum = 14.0 if kind == 'clue' else 10.0
        spacing = 10.0 if kind == 'clue' else 12.0
        size['y'] = min(size['y'], 108.0 if kind == 'clue' else 300.0)
        if '/VincentsActualLetter/' in path or '/TABORT_screenshot5/' in path:
            size['x'] += 20.0
        margin = 7.0 if kind == 'clue' else 6.0
        data.update(m_enableAutoSizing=1, m_fontSizeMin=minimum, m_fontSizeMax=limit,
                    m_fontSize=limit, m_fontSizeBase=limit, m_characterSpacing=0.0,
                    m_lineSpacing=spacing, m_margin=dict(x=margin, y=margin, z=margin, w=margin))
        # Conservative static check: use real Noto advances, reserve wrap slack and
        # account for every explicit blank line. Unity still measures the final glyphs.
        font = fonts.get(minimum)
        if font is None:
            font = fonts[minimum] = ImageFont.truetype(str(FONT), round(minimum * 4))
        width = (size['x'] - 2 * margin) * .94
        lines = 0
        for paragraph in data['m_text'].splitlines():
            lines += 1
            advance = 0.0
            for char in paragraph:
                char_width = font.getlength(char) / 4
                if advance and advance + char_width > width:
                    lines += 1
                    advance = 0.0
                advance += char_width
        estimated = lines * minimum * 1.57
        if estimated > size['y'] - 2 * margin:
            raise ValueError(f'Even minimum size may overflow {entry["resource"]}: {estimated:.1f}')
        rect.save_typetree(box)
        if changed is None:
            obj.save_typetree(data)
        report.append({'path_id': ident, 'rect_id': rect.path_id, 'kind': kind, 'path': path,
                       'before': before, 'after': [size['x'], size['y'], limit, spacing],
                       'min_font': minimum, 'estimated_min_height': round(estimated, 2),
                       'text_sha256': hashlib.sha256(data['m_text'].encode('utf-8')).hexdigest()})
    ids = {row['path_id'] for row in report}
    if len(ids) != len(report) or not {55313, 55341, 55713}.issubset(ids):
        raise ValueError('The screenshot fixtures or scene mapping changed')
    return scene, report


def build(out):
    env = load_game(PROJECT / 'Game')
    installed = next(a for a in env.files.values() if Path(a.name).name == 'level1')
    source = PROJECT / 'Work/LocalPatch/The Stamp_Data/level1'
    # Use the preserved v1.0 scene bytes regardless of the current installation.
    manifest = json.loads((PROJECT / 'Work/LocalPatch/install-manifest.json').read_text(encoding='utf-8'))
    if hashlib.sha256(source.read_bytes()).hexdigest() != manifest['The Stamp_Data/level1']['localized']:
        raise ValueError('The v1.0 scene does not match its installation manifest')
    baseline = env.load_file(str(source.resolve()))
    installed_key = next(k for k, a in env.files.items() if a is installed)
    del env.files[installed_key]
    original_objects = {i: hashlib.sha256(obj.get_raw_data()).digest() for i, obj in baseline.objects.items()}
    scene, report = apply_layout(env)
    out.mkdir(parents=True, exist_ok=False)
    output = out / 'level1'
    output.write_bytes(scene.save())
    reopened = UnityPy.load(str(output), str(PROJECT / 'Game/The Stamp_Data/globalgamemanagers.assets'))
    reopened.typetree_generator = env.typetree_generator
    verified = next(a for a in reopened.files.values() if Path(a.name).name == 'level1')
    expected = {row[name] for row in report for name in ('path_id', 'rect_id')}
    assert original_objects.keys() == verified.objects.keys()
    altered = {i for i, obj in verified.objects.items() if hashlib.sha256(obj.get_raw_data()).digest() != original_objects[i]}
    assert altered == expected, (altered - expected, expected - altered)
    for row in report:
        obj = verified.objects[row['path_id']].read_typetree()
        assert hashlib.sha256(obj['m_text'].encode('utf-8')).hexdigest() == row['text_sha256']
        assert obj['m_enableAutoSizing'] and obj['m_fontSizeMin'] == row['min_font']
        rect = verified.objects[row['rect_id']].read_typetree()
        assert abs(rect['m_SizeDelta']['y'] - row['after'][1]) < .001
    (out / 'layout-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8', newline='\n')
    print(f'Verified {len(report)} layouts and {len(altered)} changed Unity objects')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    build(parser.parse_args().out)
