"""Build scene text and a TMP CJK fallback from the approved translation."""
import argparse
from io import BytesIO
import json
from pathlib import Path

import UnityPy
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from extract import DISPLAY_FIELDS, MANAGED_LITERALS, PROJECT, ROOT, load_game, scene_occurrences
from scene_layout import apply_layout
from workflow_resource_occurrences import project_resolutions

FONT_FILE = ROOT / 'Tools/Fonts/NotoSC/NotoSerifSC-variable.ttf'
FONT_ID = 46
TMP_FALLBACK_ID = 65
TMP_SETTINGS_ID = 69


def font_bytes(targets):
    font = TTFont(FONT_FILE, recalcTimestamp=False)
    font = instantiateVariableFont(font, {'wght': 500}, inplace=True)
    required = {ord(char) for text in targets for char in text if ord(char) > 127 and char.isprintable()}
    available = set(font.getBestCmap())
    missing = required - available
    if missing:
        raise ValueError('Missing fallback glyphs: ' + ''.join(chr(c) for c in sorted(missing)))
    select = subset.Subsetter()
    select.populate(unicodes=required | set(range(32, 127)))
    select.subset(font)
    binary = BytesIO()
    font.save(binary)
    return binary.getvalue()


def apply_font(assets, binary):
    font = assets['resources.assets'].objects[FONT_ID]
    data = font.read_typetree()
    if data['m_Name'] != 'LiberationSans' or not data['m_FontData']:
        raise ValueError('Unexpected original embedded font')
    data['m_FontData'] = list(binary)
    data['m_FontNames'] = ['Noto Serif SC']
    font.save_typetree(data)
    fallback = assets['resources.assets'].objects[TMP_FALLBACK_ID]
    data = fallback.read_typetree()
    if (data['m_SourceFontFile'] != {'m_FileID': 0, 'm_PathID': FONT_ID}
            or data['m_AtlasPopulationMode'] != 1 or data['m_CharacterTable']):
        raise ValueError('TMP fallback is not an empty dynamic atlas')
    data['m_IsMultiAtlasTexturesEnabled'] = 1
    fallback.save_typetree(data)
    settings = assets['resources.assets'].objects[TMP_SETTINGS_ID]
    data = settings.read_typetree()
    if data['m_Name'] != 'TMP Settings' or data['m_fallbackFontAssets']:
        raise ValueError('Unexpected global fallback settings')
    data['m_fallbackFontAssets'] = [{'m_FileID': 0, 'm_PathID': TMP_FALLBACK_ID}]
    settings.save_typetree(data)


def build(game, out):
    source = PROJECT / 'the-stamp_text.csv'
    translated = PROJECT / 'the-stamp_text_translated.csv'
    resolver = project_resolutions(PROJECT, source, translated)
    env = load_game(game)
    assets = {Path(asset.name).name: asset for asset in env.files.values()}
    changed = {}
    for row in scene_occurrences(env):
        locator = row['resource']
        asset_name, key = locator.split('#')
        path_id, field = key.split('/')
        translated_text = resolver.resolve(locator, row['source'])
        key = (asset_name, int(path_id))
        if key not in changed:
            changed[key] = assets[asset_name].objects[key[1]].read_typetree()
        changed[key][field] = translated_text
    literals = []
    for i, (type_name, literal, _) in enumerate(MANAGED_LITERALS, 1):
        translated_text = resolver.resolve(f'Assembly-CSharp.dll#{type_name}/literal-{i}', literal)
        literals.append({'source': literal, 'target': translated_text})
    resolver.finish()
    apply_layout(env, changed=changed)
    binary = font_bytes(resolver.targets)
    text_fields = {field for fields in DISPLAY_FIELDS.values() for field in fields}
    for (name, path_id), data in changed.items():
        assets[name].objects[path_id].save_typetree(data)
    apply_font(assets, binary)
    out.mkdir(parents=True, exist_ok=False)
    patched_assets = {'resources.assets', *(name for name, _ in changed)}
    for name in sorted(patched_assets):
        (out / name).write_bytes(assets[name].save())
    manager = game / 'The Stamp_Data/globalgamemanagers.assets'
    reopened = UnityPy.load(str(manager), *(str(out / name) for name in sorted(patched_assets)))
    reopened.typetree_generator = env.typetree_generator
    verified = {Path(asset.name).name: asset for asset in reopened.files.values()}
    for name in patched_assets:
        if verified[name].objects.keys() != assets[name].objects.keys():
            raise ValueError(f'Object table changed while writing {name}')
    for (name, path_id), fields in changed.items():
        readback = verified[name].objects[path_id].read_typetree()
        for field in text_fields & fields.keys():
            if readback[field] != fields[field]:
                raise ValueError(f'Text changed during serialization: {name}#{path_id}/{field}')
    (out / 'managed-literals.json').write_text(json.dumps(literals, ensure_ascii=False), encoding='utf-8')
    print(f'Serialized {len(changed)} scene objects and {len(literals)} managed text fields')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=PROJECT / 'Game')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    build(args.game, args.out)
