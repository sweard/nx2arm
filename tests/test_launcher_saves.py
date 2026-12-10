"""The save packages: out to a zip and back in, the Android app's own format."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from launcher import library, saves   # noqa: E402

TITLE = '0100000000010000'


def make_game(root, name='Mario', title_id=TITLE):
    pack = Path(root) / title_id
    pack.mkdir(parents=True, exist_ok=True)
    (pack / 'nx2a-data.json').write_text(
        json.dumps({'title_id': title_id, 'name': name, 'version': '1.0'}), encoding='utf-8')
    return library.game_of(pack)


def write_save(game, device=False):
    """A live save (and a device save) with a little tree in it."""
    live = saves.live_dir(game)
    (live / 'slot1').mkdir(parents=True)
    (live / 'slot1' / 'data.bin').write_bytes(b'save-data')
    (live / 'empty').mkdir()   # an empty folder is kept
    if device:
        dev = saves.device_dir(game)
        dev.mkdir()
        (dev / 'common.dat').write_bytes(b'device-data')


def read_zip(path):
    with zipfile.ZipFile(path) as archive:
        return {i.filename: archive.read(i) for i in archive.infolist() if not i.is_dir()}


class TitleIdIn(unittest.TestCase):
    def test_the_name_carries_the_title_id(self):
        self.assertEqual(saves.title_id_in(f'Mario-{TITLE}-20260101-120000.zip'), TITLE)

    def test_a_name_without_a_title_id_carries_none(self):
        self.assertIsNone(saves.title_id_in('save-20260101.zip'))
        self.assertIsNone(saves.title_id_in('not-a-package.txt'))
        self.assertIsNone(saves.title_id_in(f'{TITLE}.zip'))   # too few parts
        self.assertIsNone(saves.title_id_in('Mario-010000000001000G-20260101.zip'))   # not hex


class Export(unittest.TestCase):
    def test_the_package_holds_the_tree_and_the_device_save(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            write_save(game, device=True)
            bundle = saves.export_save(game, root)
            self.assertIsNotNone(bundle)
            self.assertTrue(bundle.name.startswith(f'Mario-{TITLE}-'))
            entries = read_zip(bundle)
            stem = bundle.name[:-len('.zip')]
            self.assertEqual(entries[f'{stem}/slot1/data.bin'], b'save-data')
            self.assertEqual(entries[f'{stem}.device/common.dat'], b'device-data')
            with zipfile.ZipFile(bundle) as archive:   # the empty folder is kept
                self.assertIn(f'{stem}/empty/', archive.namelist())

    def test_no_save_is_none(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            self.assertIsNone(saves.export_save(game, root))

    def test_two_exports_in_the_same_second_get_free_names(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            write_save(game)
            first = saves.export_save(game, root)
            second = saves.export_save(game, root)
            self.assertNotEqual(first, second)
            self.assertTrue(second.is_file())


class Unpack(unittest.TestCase):
    def unpack(self, entries, root):
        package = Path(root) / 'package.zip'
        with zipfile.ZipFile(package, 'w') as archive:
            for name, data in entries.items():
                # Keep the supplied archive spelling even on hosts where ZipInfo normalizes it.
                member = zipfile.ZipInfo(name)
                member.filename = name
                archive.writestr(member, data)
        return saves._unpack(package, Path(root) / 'out')

    def test_a_single_tree_and_its_device_save(self):
        with tempfile.TemporaryDirectory() as root:
            pkg = self.unpack({'tree/a.bin': b'a', 'tree.device/d.bin': b'd'}, root)
            self.assertEqual(pkg.tree.name, 'tree')
            self.assertEqual(pkg.device.name, 'tree.device')

    def test_files_in_the_root_are_the_tree(self):
        with tempfile.TemporaryDirectory() as root:
            pkg = self.unpack({'a.bin': b'a'}, root)
            self.assertEqual(pkg.tree, Path(root) / 'out')
            self.assertIsNone(pkg.device)

    def test_several_trees_merge_one_folder_per_tree(self):
        """A save with more than one user in it."""
        with tempfile.TemporaryDirectory() as root:
            pkg = self.unpack({'user1/a.bin': b'a', 'user2/b.bin': b'b'}, root)
            self.assertEqual(pkg.tree, Path(root) / 'out' / 'tree')
            self.assertEqual((pkg.tree / 'user1' / 'a.bin').read_bytes(), b'a')
            self.assertEqual((pkg.tree / 'user2' / 'b.bin').read_bytes(), b'b')

    def test_a_path_that_escapes_is_refused(self):
        for name in ('../out.bin', '/abs.bin', 'a\\b.bin', 'c:/x.bin'):
            with tempfile.TemporaryDirectory() as root:
                with self.assertRaises(saves.Refused, msg=name):
                    self.unpack({name: b'x'}, root)

    def test_a_package_without_files_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(saves.Refused):
                self.unpack({'only-a-folder/': b''}, root)

    def test_too_many_entries_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            original = saves.MAX_ENTRIES
            saves.MAX_ENTRIES = 3
            try:
                with self.assertRaises(saves.Refused):
                    self.unpack({f'f{k}.bin': b'x' for k in range(4)}, root)
            finally:
                saves.MAX_ENTRIES = original


class Import(unittest.TestCase):
    def package_for(self, game, root):
        """A package the way the Android app writes it: the tree under the stem."""
        write_save(game)
        bundle = saves.export_save(game, root)
        self.assertIsNotNone(bundle)
        return bundle

    def test_import_replaces_the_live_save_and_backs_the_old_one_up(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            write_save(game)   # the save that is there now
            package = self.package_for(make_game(Path(root) / 'other'), root)
            # the package's tree says 'save-data' too; make it say something else
            with zipfile.ZipFile(package) as archive:
                stem = next(n.split('/')[0] for n in archive.namelist())
            newer = Path(root) / 'newer.zip'
            with zipfile.ZipFile(newer, 'w') as archive:
                archive.writestr(f'{stem}/slot1/data.bin', b'imported-data')
            backup = saves.import_save(game, newer)
            self.assertEqual((saves.live_dir(game) / 'slot1' / 'data.bin').read_bytes(),
                             b'imported-data')
            self.assertIsNotNone(backup)
            self.assertEqual(backup.parent, game.path / saves.BACKUPS)
            self.assertTrue(backup.name.endswith('-before-import.zip'))
            entries = read_zip(backup)   # the backup holds the old save
            self.assertEqual(entries[f'{backup.name[:-4]}/slot1/data.bin'], b'save-data')
            self.assertFalse((game.path / '.save-import').exists())   # the staging is gone

    def test_import_installs_the_device_save(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            write_save(game, device=True)
            package = saves.export_save(game, root)
            saves.import_save(game, package)
            self.assertEqual((saves.device_dir(game) / 'common.dat').read_bytes(), b'device-data')

    def test_an_import_without_a_current_save_makes_no_backup(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            other = make_game(Path(root) / 'other')
            write_save(other)
            package = saves.export_save(other, root)
            self.assertIsNone(saves.import_save(game, package))
            self.assertFalse((game.path / saves.BACKUPS).exists())
            self.assertEqual((saves.live_dir(game) / 'slot1' / 'data.bin').read_bytes(),
                             b'save-data')

    def test_a_broken_package_never_touches_the_save(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            write_save(game)
            broken = Path(root) / 'broken.zip'
            broken.write_bytes(b'this is not a zip')
            with self.assertRaises(Exception):
                saves.import_save(game, broken)
            self.assertEqual((saves.live_dir(game) / 'slot1' / 'data.bin').read_bytes(),
                             b'save-data')
            self.assertFalse((game.path / saves.BACKUPS).exists())   # no import, no backup


if __name__ == '__main__':
    unittest.main()
