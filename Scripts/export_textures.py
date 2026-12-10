"""Export the game's Unity Texture2D sources for the shared OCR workflow."""
import argparse
import json
from pathlib import Path

import UnityPy

from extract import PROJECT


ASSETS = ('resources.assets', 'sharedassets0.assets', 'sharedassets1.assets')


def export(game, output, provenance_path):
    data = game / 'The Stamp_Data'
    if provenance_path.exists():
        raise FileExistsError(provenance_path)
    output.mkdir(parents=True, exist_ok=False)
    provenance = {}
    for name in ASSETS:
        env = UnityPy.load(str(data / name))
        stream = data / (name + '.resS')
        env.load_file(stream.read_bytes(), name=stream.name)
        for obj in env.objects:
            if obj.type.name != 'Texture2D':
                continue
            texture = obj.read()
            if not texture.m_Width or not texture.m_Height:
                continue
            filename = f'{name}-{obj.path_id}.png'
            texture.image.save(output / filename)
            provenance[filename] = {'asset': name, 'path_id': obj.path_id, 'texture_name': texture.m_Name}
    provenance_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Exported {len(provenance)} textures')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=PROJECT / 'Game')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--provenance', type=Path, required=True)
    args = parser.parse_args()
    export(args.game, args.out, args.provenance)
