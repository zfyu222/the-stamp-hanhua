"""Extract player-facing Unity scene fields and verified managed literals."""
import json
import re
import sys
from pathlib import Path

import UnityPy
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT.parents[1]
sys.path.insert(0, str(ROOT / 'Tools/localization'))
from workflow_resource_occurrences import export_occurrences

ENGINE_VERSION = '2021.3.7f1'
DATA_FILES = ('level0', 'level1', 'globalgamemanagers.assets',
              'sharedassets0.assets', 'sharedassets1.assets', 'resources.assets')
DISPLAY_FIELDS = {
    'TextMeshProUGUI': ('m_text',),
    'ChapterTitle': ('dateTextStr', 'dayNumberTextStr'),
    'ClientSessionTitle': ('dateTextStr', 'weekdayTextStr', 'clientNameTextStr', 'sessionNumberTextStr'),
}
PRESERVED = {'THE', 'ST', 'AMP', 'NEEDS DEVELOPMENT', 'Game started 2023/33/44 dfdfdf'}
CREDIT_NAMES = {'Basse', 'Luna', 'LyraW', 'MylingEnsemble', 'Names', 'Nimavoha', 'SamirElAlaoui',
                'SebastianMarquezCladera', 'SturePallarp', 'Szegvari', 'Tyops'}
MANAGED_LITERALS = (
    ('GameManager', '\n\nYou have died. Your mission has failed.', '结局提示'),
    ('GameManager', 'Or has it?', '结局选择'),
    ('GameManager', 'Return to the main menu.', '结局选择'),
    ('SaveSystem', 'Started ', '存档列表的日期前缀'),
)


def load_game(game):
    data = game / 'The Stamp_Data'
    env = UnityPy.load(*(str(data / name) for name in DATA_FILES))
    generator = TypeTreeGenerator(ENGINE_VERSION)
    generator.load_local_game(str(game))
    env.typetree_generator = generator
    return env


def hierarchy(game_object):
    names = []
    while game_object:
        names.append(game_object.m_Name)
        parent = next((component.component.deref_parse_as_object().m_Father
                       for component in game_object.m_Component
                       if component.component.deref().type.name in ('RectTransform', 'Transform')), None)
        game_object = parent.deref_parse_as_object().m_GameObject.deref_parse_as_object() if parent else None
    return '/'.join(reversed(names))


def scene_occurrences(env):
    for obj in sorted(env.objects, key=lambda item: (Path(item.assets_file.name).name, item.path_id)):
        if obj.type.name != 'MonoBehaviour':
            continue
        head = obj.parse_monobehaviour_head()
        script = head.m_Script.deref_parse_as_object().m_ClassName
        if script not in DISPLAY_FIELDS:
            continue
        scene_file = Path(obj.assets_file.name).name
        fields = obj.read_typetree()
        go = head.m_GameObject.deref_parse_as_object()
        for field in DISPLAY_FIELDS[script]:
            value = fields[field]
            if (not re.search(r'[A-Za-z]{2}', value) or value.strip() in PRESERVED
                    or re.fullmatch(r'[A-Z]+\d+[A-Z]?', value.strip())
                    or value.startswith('vnvbnvbn') or go.m_Name in CREDIT_NAMES):
                continue
            scene = hierarchy(go)
            group = '剧情叙述与文档' if go.m_Name in ('MemoryPhrase', 'JadenFile', 'VeraFile') else '界面与场景文字'
            resource = f'{scene_file}#{obj.path_id}/{field}'
            note = ('保留解谜所用的拉丁字母、符号和编号。文字结构按实际标签和段落处理。'
                    if group == '剧情叙述与文档' else '')
            yield {'resource': resource, 'source': value, 'context': {
                'resource': resource, 'scene': '/'.join(scene.split('/')[:2]), 'group': 'The Stamp 全文',
                'text_type': group, 'note': '；'.join(filter(None, (note, '场景对象 ' + scene))),
            }}


def main():
    env = load_game(PROJECT / 'Game')
    rows = list(scene_occurrences(env))
    for index, (type_name, source, note) in enumerate(MANAGED_LITERALS, 1):
        resource = f'Assembly-CSharp.dll#{type_name}/literal-{index}'
        rows.append({'resource': resource, 'source': source, 'context': {
            'resource': resource, 'group': 'The Stamp 全文', 'text_type': '程序集显示文字', 'note': note,
        }})
    prefix = PROJECT / 'the-stamp_text'
    total = export_occurrences(rows, prefix.with_suffix('.csv'), prefix.with_suffix('.mapping.json'))
    prefix.with_suffix('.context.json').write_text(json.dumps(
        {i: row['context'] for i, row in enumerate(rows, 1)}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{total} display occurrences')


if __name__ == '__main__':
    main()
