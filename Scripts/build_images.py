"""Import visually approved, same-sized images into the named Unity textures."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops
import UnityPy

EXPECTED_IMAGES = {
    46: 'floorPlan4',
    61: 'libraryLogo2',
}
ASSET = 'sharedassets1.assets'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_asset(asset, stream):
    env = UnityPy.load(str(asset))
    env.load_file(stream.read_bytes(), name=stream.name)
    return env, next(file for file in env.files.values() if hasattr(file, 'objects'))


def build(game, patch, out):
    from extract import ROOT
    import sys
    sys.path.insert(0, str(ROOT / 'Tools/image_text'))
    from core import pixel_hash

    data_dir = game / 'The Stamp_Data'
    manifest = json.loads((patch / 'IMAGE_PATCH_MANIFEST.json').read_text(encoding='utf-8-sig'))
    if manifest.get('status') != 'ready_for_engine_adapter' or manifest.get('installed') is not False:
        raise ValueError('A verified, uninstalled texture manifest is required')
    mips = {}
    asset_path = data_dir / ASSET
    stream = data_dir / (ASSET + '.resS')
    _, asset = load_asset(asset_path, stream)
    for item in manifest['files']:
        locations = {provenance['path_id'] for entry in manifest['entries']
                     if entry['image_id'] == item['image_id'] for source in entry['sources']
                     if (provenance := source.get('provenance', {})).get('asset') == ASSET
                     and provenance.get('path_id') in EXPECTED_IMAGES}
        if len(locations) != 1:
            raise ValueError('Unexpected image source in the verified payload')
        path_id = locations.pop()
        if path_id in mips:
            raise ValueError(f'Duplicate texture {path_id}')
        obj = asset.objects[path_id]
        texture = obj.read()
        expected_name = EXPECTED_IMAGES[path_id]
        if texture.m_Name != expected_name or pixel_hash(texture.image.convert('RGBA')) != item['image_id']:
            raise ValueError(f'Original texture does not match approved patch source: {expected_name}')
        image_path = (patch / item['path']).resolve()
        if not image_path.is_relative_to(patch.resolve()) or sha256(image_path.read_bytes()) != item['sha256']:
            raise ValueError(f'Changed approved texture: {expected_name}')
        with Image.open(image_path) as patched:
            if patched.mode != 'RGBA' or patched.size != (texture.m_Width, texture.m_Height):
                raise ValueError(f'Image dimensions or alpha format changed: {expected_name}')
            texture.set_image(patched, target_format=4, mipmap_count=texture.m_MipCount)
            texture.save()
            mips[path_id] = patched.copy()
    if set(mips) != set(EXPECTED_IMAGES):
        raise ValueError('Expected both localized images from the approved manifest')
    destination = out / ASSET
    if destination.exists():
        raise FileExistsError(destination)
    out.mkdir(parents=True, exist_ok=True)
    with destination.open('xb') as stream_out:
        stream_out.write(asset.save())
    _, rebuilt = load_asset(destination, stream)
    for path_id, expected in mips.items():
        actual = rebuilt.objects[path_id].read().image.convert('RGBA')
        if ImageChops.difference(actual, expected).getbbox(alpha_only=False):
            raise ValueError(f'Texture {path_id} changed during serialization')
    print(f'Verified {len(mips)} textures in {destination}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--patch', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    build(args.game, args.patch, args.out)
