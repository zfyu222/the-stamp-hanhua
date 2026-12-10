"""Remove floor-plan lettering in the alpha channel without smearing map rules."""
import argparse
from pathlib import Path
import json
import hashlib
import math
import shutil

import cv2
import numpy as np
from PIL import Image


def repair_map(staged_cleanup, destination):
    shutil.copytree(staged_cleanup, destination)
    manifest_path = destination / 'IMAGE_PATCH_MANIFEST.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    entries = [entry for entry in manifest['entries'] if any(
        source.get('provenance', {}).get('texture_name') == 'floorPlan4' for source in entry['sources'])]
    image_id, = {entry['image_id'] for entry in entries}
    file, = (row for row in manifest['files'] if row['image_id'] == image_id)
    with Image.open(file['source']) as image:
        original = image.convert('RGBA')
    alpha = np.asarray(original.getchannel('A'))
    mask = np.zeros_like(alpha, dtype=bool)
    visible = (alpha > 105).astype('uint8')
    keep = np.zeros_like(visible)
    for dims in ((1, 51), (39, 1)):
        keep |= cv2.morphologyEx(visible, cv2.MORPH_OPEN, np.ones(dims, np.uint8))
    for line in cv2.HoughLinesP(visible, 1, np.pi / 180, 55, minLineLength=64, maxLineGap=2).reshape(-1, 4):
        x1, y1, x2, y2 = map(int, line)
        if abs(x2 - x1) > 16 and abs(y2 - y1) > 16:
            cv2.line(keep, (x1, y1), (x2, y2), 1, 2)
    # These short plan rules are interrupted in the printed source by a label.
    keep[122:161, 833:838] = 1
    keep[132:156, 449:454] = 1
    keep[248:284, 294:300] = 1
    letters = cv2.dilate((alpha > 100).astype('uint8'), np.ones((3, 3), np.uint8)) != 0
    for entry in entries:
        x0, y0, x1, y1 = entry['box']
        region = np.s_[math.floor(y0):math.ceil(y1), math.floor(x0):math.ceil(x1)]
        mask[region] |= letters[region] & (keep[region] == 0)
        entry['rendering']['inpaint'] = 'alpha_texture_opening'
    # Estimate background only from nearby grain pixels so neither black halos nor bright wall strokes enter the fills.
    background = (alpha < 95) & (keep == 0)
    weight = cv2.GaussianBlur(background.astype('float32'), (21, 21), 3.5)
    sample = cv2.GaussianBlur(np.where(background, alpha, 0).astype('float32'), (21, 21), 3.5)
    baseline = np.divide(sample, weight, out=alpha.astype('float32'), where=weight > 0.01)
    original.putalpha(Image.fromarray(np.where(mask, baseline, alpha).astype('uint8')))
    target = destination / file['path']
    mask_path = destination / file['mask']
    original.save(target)
    Image.fromarray(mask.astype('uint8') * 255).save(mask_path)
    file['sha256'] = hashlib.sha256(target.read_bytes()).hexdigest()
    file['mask_sha256'] = hashlib.sha256(mask_path.read_bytes()).hexdigest()
    manifest['floor_alpha_adapter'] = {'input_manifest': hashlib.sha256((staged_cleanup / manifest_path.name).read_bytes()).hexdigest(),
                                       'image_id': image_id}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('staged_cleanup', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    repair_map(args.staged_cleanup, args.destination)
