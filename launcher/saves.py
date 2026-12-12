"""The game's save, out to a package and back in — the same package the Android app
writes, so a save travels between the phone and the Linux machine as it is.

The live save is the pack's own ``save/`` folder (the host's DM_SAVE default; the
device save of a game that mounts one is ``save_device/`` beside it).  A package is a
zip: the save tree under one folder named after the package, the device save under
``<that folder>.device/`` — the layout the Android app's SaveBackup writes and reads,
so a package from the phone imports here unchanged.

An import replaces the live save whole: the package is unpacked beside the pack first
(a broken package never touches the save), the current save is backed up into the
pack's ``saves/`` folder (kept across rebuilds — porter/datapack.py), and the new tree
takes the old one's place with a stage-and-rollback swap.  The caller refuses to run
any of this while the game is up: the host commits the save periodically, and a tree
copied mid-commit is not a save.
"""
from __future__ import annotations

import os
import shutil
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from launcher.library import Game

EXT = 'zip'
LIVE = 'save'           # the live save in the pack (the host's DM_SAVE default)
DEVICE = 'save_device'  # the device save, when the game mounts one (<DM_SAVE>_device)
BACKUPS = 'saves'       # the player's backups in the pack (kept across rebuilds)

# How much a package may unpack to (a save is small; a package from elsewhere is not
# to be trusted) — the same caps as the Android app's SaveBackup.
MAX_UNPACKED = 512 * 1024 * 1024
MAX_ENTRIES = 20000


class Refused(Exception):
    """A package that was refused: the reason, and the entry that caused it."""

    def __init__(self, reason: str, entry: str = ''):
        self.reason = reason
        self.entry = entry
        super().__init__(f'{reason}: {entry}' if entry else reason)


@dataclass(frozen=True)
class Package:
    """What a package holds: the save tree, and the device save beside it."""
    tree: Path
    device: Path | None


def title_id_in(name: str) -> str | None:
    """The title ID a package's name carries, or None when it carries none (the same
    rule as the Android app: the third-from-last '-'-separated part of the stem)."""
    if not name.lower().endswith(f'.{EXT}'):
        return None
    parts = name[:-len(EXT) - 1].split('-')
    if len(parts) < 3:
        return None
    candidate = parts[-3]
    if len(candidate) != 16 or not all(c in '0123456789abcdefABCDEF' for c in candidate):
        return None
    return candidate.upper()


def live_dir(game: Game) -> Path:
    return game.path / LIVE


def device_dir(game: Game) -> Path:
    return game.path / DEVICE


def _trees(game: Game) -> tuple[Path | None, Path | None]:
    """The live tree and the device tree, each only when it holds something."""
    live, device = live_dir(game), device_dir(game)
    main = live if live.is_dir() and any(live.iterdir()) else None
    dev = device if device.is_dir() and any(device.iterdir()) else None
    return main, dev


def has_save(game: Game) -> bool:
    """The game has saved (a live tree or a device tree with something in it)."""
    main, dev = _trees(game)
    return main is not None or dev is not None


def _sanitize(name: str) -> str:
    """A name that is safe in a file name and in a zip entry (the Android rule)."""
    return ''.join(c if (c.isalnum() or c in '-_.') else '_' for c in name).strip('_. ')[:60]


def package_name(game_name: str, title_id: str, stamp: str) -> str:
    """The package's file name: <game>-<titleId>-<stamp>.zip."""
    return f'{_sanitize(game_name) or "save"}-{_sanitize(title_id) or "unknown"}-{stamp}.{EXT}'


def _free_name(dest: Path) -> Path:
    """A package name that is not taken yet (two exports in the same second would
    share one name)."""
    if not dest.exists():
        return dest
    stem = dest.name[:-len(EXT) - 1]
    k = 2
    while True:
        candidate = dest.with_name(f'{stem}-{k}.{EXT}')
        if not candidate.exists():
            return candidate
        k += 1


def _write_tree(archive: zipfile.ZipFile, src: Path, top: str) -> None:
    """src's tree under the entry folder `top`, byte for byte; an empty folder is kept."""
    for entry in sorted(src.rglob('*')):
        rel = entry.relative_to(src).as_posix()
        name = f'{top}/{rel}'
        if entry.is_dir():
            if not any(entry.iterdir()):
                archive.writestr(f'{name}/', '')
        else:
            archive.write(entry, name)


def _write_package(main: Path | None, dev: Path | None, stem: str, bundle: Path) -> None:
    """The package: the save tree under `stem/`, the device save under `stem.device/`."""
    with zipfile.ZipFile(bundle, 'w', zipfile.ZIP_DEFLATED) as archive:
        if main is not None:
            _write_tree(archive, main, stem)
        if dev is not None:
            _write_tree(archive, dev, f'{stem}.device')


def export_save(game: Game, dest_dir: Path | str) -> Path | None:
    """The live save as a package in dest_dir; None when the game has not saved yet."""
    main, dev = _trees(game)
    if main is None and dev is None:
        return None
    stamp = time.strftime('%Y%m%d-%H%M%S')
    name = package_name(game.name, game.title_id, stamp)
    bundle = _free_name(Path(dest_dir) / name)
    _write_package(main, dev, name[:-len(EXT) - 1], bundle)
    return bundle


def _unpack(package: Path, dest: Path) -> Package:
    """Unpack a package into dest: the save tree it holds and the device save beside it.

    A package from elsewhere is not trusted — an entry whose path points out of dest is
    refused, and the entry count and the unpacked size are capped.  A package that holds
    no file at all is refused as well: it is not a save package, and importing it would
    replace the player's save with nothing."""
    dest.mkdir(parents=True, exist_ok=True)
    entries = files = 0
    unpacked = 0
    with zipfile.ZipFile(package) as archive:
        for info in archive.infolist():
            entries += 1
            if entries > MAX_ENTRIES:
                raise Refused('too many entries')
            name = info.filename
            if info.orig_filename != name:
                raise Refused('bad path', info.orig_filename)
            if not name or name.startswith('/') or '\\' in name or ':' in name:
                raise Refused('bad path', name)
            if '..' in name.split('/'):
                raise Refused('path escapes', name)
            out = dest / name
            if not str(out.resolve()).startswith(str(dest.resolve()) + os.sep):
                raise Refused('path escapes', name)
            if info.is_dir():
                out.mkdir(parents=True, exist_ok=True)
                continue
            files += 1
            out.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, out.open('wb') as dst:
                shutil.copyfileobj(src, dst)
            unpacked += out.stat().st_size
            if unpacked > MAX_UNPACKED:
                raise Refused('too big')
    if files == 0:
        raise Refused('not a save package')
    dirs = sorted((d for d in dest.iterdir() if d.is_dir()), key=lambda d: d.name)
    devices = [d for d in dirs if d.name.endswith('.device')]
    trees = [d for d in dirs if not d.name.endswith('.device')]
    if len(trees) == 1:
        device = next((d for d in devices if d.name == trees[0].name + '.device'), None)
        return Package(trees[0], device)
    if not trees:
        return Package(dest, None)   # the files sit in the package's root
    # Several trees: a save with more than one user in it — merged, one folder per tree.
    merged = dest / 'tree'
    for tree in trees:
        _copy_tree(tree, merged / tree.name)
    return Package(merged, devices[0] if devices else None)


def _copy_tree(src: Path, dst: Path) -> None:
    """A directory tree copied file by file, byte for byte (a file that is there is replaced)."""
    if not src.is_dir():
        return
    dst.mkdir(parents=True, exist_ok=True)
    for entry in sorted(src.rglob('*')):
        rel = entry.relative_to(src)
        out = dst / rel
        if entry.is_dir():
            out.mkdir(parents=True, exist_ok=True)
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(entry, out)


def _backup_current(game: Game) -> Path | None:
    """The current save, put aside as a package in the pack's saves/ folder before an
    import replaces it (the host's own '<stamp>-before-import' convention)."""
    main, dev = _trees(game)
    if main is None and dev is None:
        return None
    backups = game.path / BACKUPS
    backups.mkdir(exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    bundle = _free_name(backups / f'{stamp}-before-import.{EXT}')
    _write_package(main, dev, bundle.name[:-len(EXT) - 1], bundle)
    return bundle


def _swap_in(tree: Path, device: Path | None, live: Path, live_device: Path) -> None:
    """Put a tree in the live save's place: the new tree is copied aside, the old one is
    renamed out of the way, the new one takes its place, and the old one is removed.
    A failure anywhere puts the old save back."""
    live.parent.mkdir(parents=True, exist_ok=True)
    new_live = live.with_name(live.name + '.import')
    new_device = live_device.with_name(live_device.name + '.import')
    shutil.rmtree(new_live, ignore_errors=True)
    shutil.rmtree(new_device, ignore_errors=True)
    _copy_tree(tree, new_live)
    if device is not None and device.is_dir():
        _copy_tree(device, new_device)
    old_live = live.with_name(live.name + '.old')
    old_device = live_device.with_name(live_device.name + '.old')
    shutil.rmtree(old_live, ignore_errors=True)
    shutil.rmtree(old_device, ignore_errors=True)
    moved_live = moved_device = installed_live = installed_device = False
    try:
        if live.exists():
            live.rename(old_live)
            moved_live = True
        if live_device.exists():
            live_device.rename(old_device)
            moved_device = True
        new_live.rename(live)
        installed_live = True
        if new_device.is_dir():
            new_device.rename(live_device)
            installed_device = True
    except OSError:
        if installed_live:
            shutil.rmtree(live, ignore_errors=True)
        if installed_device:
            shutil.rmtree(live_device, ignore_errors=True)
        if moved_live and old_live.exists():
            old_live.rename(live)
        if moved_device and old_device.exists():
            old_device.rename(live_device)
        shutil.rmtree(new_live, ignore_errors=True)
        shutil.rmtree(new_device, ignore_errors=True)
        raise
    shutil.rmtree(old_live, ignore_errors=True)
    shutil.rmtree(old_device, ignore_errors=True)


def import_save(game: Game, package: Path | str) -> Path | None:
    """A package replaces the live save.  Returns the backup the current save was put
    aside as (None when there was nothing to back up).  The package is unpacked beside
    the pack first, so a broken package never touches the save; the caller checks the
    package's name against the game's title ID and that the game is not running."""
    staging = game.path / '.save-import'   # a dot-name: the library scan passes it by
    shutil.rmtree(staging, ignore_errors=True)
    try:
        unpacked = _unpack(Path(package), staging)
        backup = _backup_current(game)
        _swap_in(unpacked.tree, unpacked.device, live_dir(game), device_dir(game))
        return backup
    finally:
        shutil.rmtree(staging, ignore_errors=True)
