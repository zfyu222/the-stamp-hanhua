"""Install or restore the verified local payload, keeping each original file."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


GAME_FILES = (
    Path('The Stamp_Data/level1'),
    Path('The Stamp_Data/resources.assets'),
    Path('The Stamp_Data/sharedassets1.assets'),
    Path('The Stamp_Data/Managed/Assembly-CSharp.dll'),
)


def hash_file(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def check_not_running():
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                             "if (Get-Process -Name 'The Stamp' -ErrorAction SilentlyContinue) { exit 73 }"],
                            check=False)
    if result.returncode:
        raise RuntimeError('Close The Stamp before updating its files')


def replace_file(source, target, expected):
    with tempfile.NamedTemporaryFile(suffix='.tmp', dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        shutil.copyfile(source, temporary)
        if hash_file(temporary) != expected:
            raise ValueError(f'Payload hash changed during copying: {source.name}')
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def update(game, payload, backup, restore, previous_payload=None):
    game = game.resolve(strict=True)
    payload = payload.resolve(strict=True)
    backup = backup.resolve()
    if (game in payload.parents or game in backup.parents or payload == backup
            or not (game / 'The Stamp.exe').is_file()):
        raise ValueError('Game, payload, and original backup must be distinct locations')
    manifest = json.loads((payload / 'install-manifest.json').read_text(encoding='utf-8'))
    if set(manifest) != {path.as_posix() for path in GAME_FILES}:
        raise ValueError('Unexpected installation file list')
    previous = {}
    if previous_payload is not None:
        previous_payload = previous_payload.resolve(strict=True)
        if previous_payload == game or game in previous_payload.parents:
            raise ValueError('Previous payload must be stored outside the game')
        previous = json.loads((previous_payload / 'install-manifest.json').read_text(encoding='utf-8'))
        if set(previous) != set(manifest):
            raise ValueError('Previous installation file list differs')
    check_not_running()
    lock = game / '.the-stamp-localization.lock'
    with lock.open('x'):
        pass
    try:
        desired_key, current_key = ('original', 'localized') if restore else ('localized', 'original')
        pending = []
        for relative in GAME_FILES:
            target = game / relative
            if not target.resolve(strict=True).is_relative_to(game):
                raise ValueError(f'Game file redirects outside installation: {relative}')
            entry = manifest[relative.as_posix()]
            original = backup / relative
            localized = payload / relative
            current = hash_file(target)
            older = previous.get(relative.as_posix())
            is_previous = (older and older['original'] == entry['original']
                           and current == older['localized'] and current != entry['localized'])
            if is_previous and hash_file(previous_payload / relative) != current:
                raise ValueError(f'Previous rollback payload changed: {relative}')
            if current not in (entry[desired_key], entry[current_key]) and not is_previous:
                raise ValueError(f'Unexpected current file version: {relative}')
            if hash_file(localized) != entry['localized']:
                raise ValueError(f'Localized payload changed: {relative}')
            if not original.exists() and current == entry['original'] and not restore:
                original.parent.mkdir(parents=True, exist_ok=True)
                replace_file(target, original, entry['original'])
            if hash_file(original) != entry['original']:
                raise ValueError(f'Original backup missing or changed: {relative}')
            if current != entry[desired_key]:
                forward, reverse = (original, localized) if restore else (localized, original)
                if is_previous:
                    reverse = previous_payload / relative
                pending.append((target, forward, entry[desired_key], reverse, current))
        check_not_running()
        updated = []
        try:
            for target, source, expected, previous, old_hash in pending:
                if hash_file(target) != old_hash:
                    raise ValueError(f'Game file changed during installation: {target.name}')
                replace_file(source, target, expected)
                updated.append((previous, target, old_hash))
            for relative in GAME_FILES:
                if hash_file(game / relative) != manifest[relative.as_posix()][desired_key]:
                    raise ValueError(f'Installation verification failed: {relative}')
        except BaseException:
            for previous, target, old_hash in reversed(updated):
                replace_file(previous, target, old_hash)
            raise
    finally:
        lock.unlink()
    print(f'Checked {len(GAME_FILES)} game files; updated {len(updated)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--payload', type=Path, required=True)
    parser.add_argument('--backup', type=Path, required=True)
    parser.add_argument('--restore', action='store_true')
    parser.add_argument('--previous-payload', type=Path)
    args = parser.parse_args()
    update(args.game, args.payload, args.backup, args.restore, args.previous_payload)
