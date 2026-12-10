"""The build configs on the desktop: the porter's environment, the import's validation,
the seed, and the packaging chain's edge staging.

No Qt here: the pages only call these functions (the offscreen UI suite needs PySide6,
which the build machine may not have — these rules must hold without it).
"""
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from launcher import configs, runner, settings   # noqa: E402
from porter import config_store                  # noqa: E402

TID = '0100B99019412000'
OTHER_TID = '01008D7016438000'


def load_frozen():
    """build_appimage_frozen.py is not in a package (the folder's name has a dash), and
    importing it puts packaging/arm-linux on sys.path and loads that folder's fetch.py --
    which would shadow phone_tools' fetch for the tests that import it later
    (test_phone_fetch).  Load it, then put sys.path and sys.modules back."""
    path_before = list(sys.path)
    modules_before = set(sys.modules)
    spec = importlib.util.spec_from_file_location('nx2a_build_appimage_frozen',
                                                  REPO / 'packaging/arm-linux/build_appimage_frozen.py')
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = path_before
        packaging = str(REPO / 'packaging/arm-linux')
        for name in set(sys.modules) - modules_before:
            loaded = sys.modules.get(name)
            if packaging in str(getattr(loaded, '__file__', '')):
                del sys.modules[name]
    return module


frozen = load_frozen()


def make_config(root, name, game=TID, files=None, schema='nx2a.config.v2',
                title='', description='', tamper=None):
    """A config folder the way config_store writes them: manifest + the listed files.
    tamper: (rel, bytes) written after the manifest, so its digest no longer matches."""
    folder = Path(root) / name
    folder.mkdir(parents=True, exist_ok=True)
    files = files if files is not None else {
        f'profile/{game or TID}/game.tsv': b'profile table\n',
        'overlay/nxnative/dm/host/hle.c': b'patched engine file\n',
    }
    digests = {}
    for rel, content in files.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        digests[rel] = hashlib.sha256(content).hexdigest()
    man = {'schema': schema, 'game': game, 'title': title or name, 'description': description,
           'name_en': '', 'name_zh': '', 'source': 'test', 'base_code_version': '0.4.1@test',
           'created_at': '2026-12-01T00:00:00', 'updated_at': '2026-12-01T00:00:00',
           'files': digests, 'base_refs': {}}
    (folder / 'manifest.json').write_text(json.dumps(man, indent=2) + '\n', encoding='utf-8')
    if tamper is not None:
        rel, content = tamper
        (folder / rel).write_bytes(content)
    return folder


def zip_of(folder, zip_path, wrap=False):
    """The config folder as a package: flat (manifest at the root, the phone's shape) or
    wrapped (the folder zipped whole)."""
    folder = Path(folder)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for entry in sorted(folder.rglob('*')):
            if entry.is_file():
                rel = entry.relative_to(folder).as_posix()
                zf.write(entry, f'{folder.name}/{rel}' if wrap else rel)
    return Path(zip_path)


class TheEnvironment(unittest.TestCase):
    """Every porter child reads the configs home from NX2A_CONFIGS: the build page's
    picker and the porter's --config resolution land on the same folders."""

    def test_porter_env_names_the_configs_home(self):
        env = runner.porter_env()
        self.assertEqual(env['NX2A_CONFIGS'], str(settings.configs_dir()))

    def test_a_preset_configs_home_is_kept(self):
        with tempfile.TemporaryDirectory() as root:
            with mock.patch.dict(os.environ, {'NX2A_CONFIGS': root}):
                self.assertEqual(runner.porter_env()['NX2A_CONFIGS'], root)
                self.assertEqual(settings.configs_dir(), Path(root))

    def test_the_configs_home_is_created_on_first_use(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root) / 'configs'
            with mock.patch.dict(os.environ, {'NX2A_CONFIGS': str(home)}):
                self.assertFalse(home.exists())
                self.assertEqual(configs.configs_home(), home)
                self.assertTrue(home.is_dir())


class ThePortArguments(unittest.TestCase):
    """start_build's --config: main is the porter's default and passes nothing; anything
    else names a configs/ folder, and a gone folder is an error, never a fallback."""

    def test_main_passes_nothing(self):
        self.assertEqual(configs.port_args('main'), [])
        self.assertEqual(configs.port_args(''), [])
        self.assertEqual(configs.port_args(None), [])

    def test_a_config_passes_its_folder_name(self):
        with tempfile.TemporaryDirectory() as root:
            make_config(root, 'edge', game='')
            self.assertEqual(configs.port_args('edge', root), ['--config', 'edge'])

    def test_a_gone_config_is_an_error(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                configs.port_args(f'{TID}--gone', root)


class ThePersistence(unittest.TestCase):
    """The config choice is a per-game option: it rides sources.json with the rest and
    comes back on a re-port (settings.remember_port / port_source_of)."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        original = settings.SOURCES_FILE
        settings.SOURCES_FILE = Path(self.folder.name) / 'sources.json'
        self.addCleanup(lambda: setattr(settings, 'SOURCES_FILE', original))

    def test_the_config_choice_round_trips(self):
        settings.remember_port(TID, '/games/mvdk.nsp', {'fps60': True, 'config': 'edge'})
        remembered = settings.port_source_of(TID)
        self.assertEqual(remembered['config'], 'edge')
        self.assertTrue(remembered['fps60'])

    def test_a_port_without_a_config_remembers_none(self):
        settings.remember_port(TID, '/games/mvdk.nsp', {'fps60': True})
        self.assertNotIn('config', settings.port_source_of(TID))

    def test_the_selector_lists_only_the_games_own_configs(self):
        """config_store.list_configs is the selector's per-game source: another game's
        folders (and the global edge, which has no <tid>-- prefix) stay out."""
        with tempfile.TemporaryDirectory() as root:
            make_config(root, f'{TID}--fix', game=TID)
            make_config(root, f'{OTHER_TID}--fix', game=OTHER_TID)
            make_config(root, 'edge', game='')
            mine = config_store.list_configs(root, TID)
            self.assertEqual([c['name'] for c in mine], [f'{TID}--fix'])


class TheImport(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name) / 'configs'
        self.src = Path(self.folder.name) / 'src'
        self.src.mkdir()

    def test_a_valid_folder_lands_under_its_own_name(self):
        source = make_config(self.src, f'{TID}--fix', game=TID)
        landed = configs.import_config(source, self.root)
        self.assertEqual(landed, self.root / f'{TID}--fix')
        self.assertTrue((landed / 'manifest.json').is_file())
        self.assertTrue((landed / 'profile' / TID / 'game.tsv').is_file())
        self.assertTrue((landed / 'overlay' / 'nxnative/dm/host/hle.c').is_file())
        # and the landed config is one the porter lists for the game
        self.assertEqual([c['name'] for c in config_store.list_configs(self.root, TID)],
                         [f'{TID}--fix'])

    def test_an_unknown_schema_is_refused_and_nothing_lands(self):
        source = make_config(self.src, f'{TID}--fix', game=TID, schema='nx2a.config.v9')
        with self.assertRaises(ValueError):
            configs.import_config(source, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_a_digest_mismatch_is_refused(self):
        source = make_config(self.src, f'{TID}--fix', game=TID,
                             tamper=('overlay/nxnative/dm/host/hle.c', b'tampered\n'))
        with self.assertRaises(ValueError):
            configs.import_config(source, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_a_listed_file_that_is_missing_is_refused(self):
        source = make_config(self.src, f'{TID}--fix', game=TID)
        (source / 'overlay/nxnative/dm/host/hle.c').unlink()
        with self.assertRaises(ValueError):
            configs.import_config(source, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_a_folder_named_for_another_game_is_refused(self):
        source = make_config(self.src, f'{OTHER_TID}--fix', game=TID)
        with self.assertRaises(ValueError):
            configs.import_config(source, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_an_extra_file_does_not_travel(self):
        source = make_config(self.src, f'{TID}--fix', game=TID)
        (source / 'notes.txt').write_text('not part of the config', encoding='utf-8')
        landed = configs.import_config(source, self.root)
        self.assertFalse((landed / 'notes.txt').exists())

    def test_the_case_file_travels(self):
        source = make_config(self.src, f'{TID}--fix', game=TID)
        (source / 'spec.md').write_text('# the case file', encoding='utf-8')
        landed = configs.import_config(source, self.root)
        self.assertEqual((landed / 'spec.md').read_text(encoding='utf-8'), '# the case file')

    def test_a_flat_zip_lands_under_the_zips_name(self):
        source = make_config(self.src, f'{TID}--fix', game=TID)
        package = zip_of(source, self.src / f'{TID}--fix.zip')
        landed = configs.import_config(package, self.root)
        self.assertEqual(landed, self.root / f'{TID}--fix')
        self.assertTrue((landed / 'overlay/nxnative/dm/host/hle.c').is_file())

    def test_a_wrapped_zip_keeps_the_folders_name_as_the_label(self):
        source = make_config(self.src, 'myfix', game=TID)
        package = zip_of(source, self.src / 'package.zip', wrap=True)
        landed = configs.import_config(package, self.root)
        self.assertEqual(landed, self.root / f'{TID}--myfix')

    def test_a_broken_zip_is_refused(self):
        package = self.src / 'broken.zip'
        package.write_bytes(b'not a zip at all')
        with self.assertRaises(ValueError):
            configs.import_config(package, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_a_taken_name_asks_and_the_no_keeps_everything(self):
        first = make_config(self.src, f'{TID}--fix', game=TID)
        configs.import_config(first, self.root)
        elsewhere = Path(self.folder.name) / 'elsewhere'
        make_config(elsewhere, f'{TID}--fix', game=TID,
                    files={f'profile/{TID}/game.tsv': b'new table\n'})
        asked = []
        landed = configs.import_config(elsewhere / f'{TID}--fix', self.root,
                                       ask_replace=lambda name: asked.append(name) or False)
        self.assertIsNone(landed)
        self.assertEqual(asked, [f'{TID}--fix'])
        # nothing moved: the first import's content is intact
        self.assertEqual((self.root / f'{TID}--fix' / 'profile' / TID / 'game.tsv').read_bytes(),
                         b'profile table\n')

    def test_a_taken_name_asks_and_the_yes_replaces(self):
        first = make_config(self.src, f'{TID}--fix', game=TID)
        configs.import_config(first, self.root)
        elsewhere = Path(self.folder.name) / 'elsewhere'
        make_config(elsewhere, f'{TID}--fix', game=TID,
                    files={f'profile/{TID}/game.tsv': b'new table\n'})
        landed = configs.import_config(elsewhere / f'{TID}--fix', self.root,
                                       ask_replace=lambda name: True)
        self.assertEqual(landed, self.root / f'{TID}--fix')
        self.assertEqual((landed / 'profile' / TID / 'game.tsv').read_bytes(), b'new table\n')
        self.assertFalse((landed / 'overlay').exists())   # the old content is gone, not merged

    def test_an_edge_folder_lands_as_the_global_edge(self):
        source = make_config(self.src, 'edge', game='',
                             files={'overlay/nxnative/dm/host/hle.c': b'edge engine\n'})
        landed = configs.import_config(source, self.root)
        self.assertEqual(landed, self.root / 'edge')
        self.assertIsNotNone(configs.read_edge(self.root))

    def test_importing_the_config_already_in_the_home_is_refused(self):
        source = make_config(self.root, f'{TID}--fix', game=TID)
        with self.assertRaises(ValueError):
            configs.import_config(source, self.root)

    def test_what_is_not_a_folder_or_a_zip_is_refused(self):
        with self.assertRaises(ValueError):
            configs.import_config(self.src / 'nothing-here', self.root)


class TheSeed(unittest.TestCase):
    """The package's configs/edge lands in the configs home once: an existing edge is
    never overwritten, a deleted one stays deleted (until a package brings a different
    one), and a broken payload seeds nothing."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.home = Path(self.folder.name) / 'configs'
        self.payload = make_config(self.folder.name, 'edge', game='',
                                   files={'overlay/nxnative/dm/host/hle.c': b'edge v1\n'})

    def seed(self):
        return configs.seed_edge(self.home, self.payload)

    def test_the_payloads_edge_is_seeded(self):
        self.assertTrue(self.seed())
        self.assertEqual((self.home / 'edge' / 'overlay/nxnative/dm/host/hle.c').read_bytes(),
                         b'edge v1\n')
        self.assertTrue((self.home / configs.SEED_MARK).is_file())
        self.assertIsNotNone(configs.read_edge(self.home))

    def test_an_existing_edge_is_never_overwritten(self):
        self.seed()
        local = self.home / 'edge' / 'overlay/nxnative/dm/host/hle.c'
        local.write_bytes(b'the players own edge\n')
        self.assertFalse(self.seed())
        self.assertEqual(local.read_bytes(), b'the players own edge\n')

    def test_a_deleted_edge_stays_deleted(self):
        self.seed()
        import shutil
        shutil.rmtree(self.home / 'edge')
        self.assertFalse(self.seed())   # the marker remembers this very payload
        self.assertFalse((self.home / 'edge').exists())

    def test_a_package_with_a_different_edge_seeds_again(self):
        self.seed()
        import shutil
        shutil.rmtree(self.home / 'edge')
        make_config(self.folder.name, 'edge', game='',
                    files={'overlay/nxnative/dm/host/hle.c': b'edge v2\n'})
        self.assertTrue(self.seed())
        self.assertEqual((self.home / 'edge' / 'overlay/nxnative/dm/host/hle.c').read_bytes(),
                         b'edge v2\n')

    def test_a_broken_payload_is_not_seeded(self):
        (self.payload / 'manifest.json').write_text('{not json', encoding='utf-8')
        self.assertFalse(self.seed())
        self.assertFalse((self.home / 'edge').exists())

    def test_no_payload_no_seed(self):
        self.assertFalse(configs.seed_edge(self.home, Path(self.folder.name) / 'nowhere'))
        self.assertFalse((self.home / 'edge').exists())


class TheChoiceRows(unittest.TestCase):
    """The picker rows a choice sheet offers (the runtime rebuild's sheet): main always,
    the edge while valid, the game's own configs only."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name) / 'configs'

    def test_main_only_when_nothing_is_here(self):
        rows = configs.choice_rows(self.root, TID)
        self.assertEqual([r['value'] for r in rows], ['main'])

    def test_edge_while_valid_gone_once_broken(self):
        make_config(self.root, 'edge', game='')
        rows = configs.choice_rows(self.root, TID)
        self.assertEqual([r['value'] for r in rows], ['main', 'edge'])
        (self.root / 'edge' / 'manifest.json').write_text('not json', encoding='utf-8')
        rows = configs.choice_rows(self.root, TID)
        self.assertEqual([r['value'] for r in rows], ['main'])

    def test_the_game_lists_its_own_configs_only(self):
        make_config(self.root, f'{TID}--community', game=TID, title='the fix')
        make_config(self.root, f'{OTHER_TID}--x', game=OTHER_TID)
        rows = configs.choice_rows(self.root, TID)
        self.assertEqual([r['value'] for r in rows], ['main', f'{TID}--community'])
        self.assertEqual(rows[1]['title'], 'the fix')

    def test_no_title_id_skips_the_per_game_rows(self):
        make_config(self.root, f'{TID}--a', game=TID)
        rows = configs.choice_rows(self.root, '')
        self.assertEqual([r['value'] for r in rows], ['main'])


class TheToolRoot(unittest.TestCase):
    """tool_root: NX2A_REPO wins; without it, the tree is inferred from the porter
    package's location - one code tree holding both nxnative/ and porter/."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.env = mock.patch.dict(os.environ)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_the_variable_wins_when_set(self):
        with mock.patch.dict(os.environ, {'NX2A_REPO': '/somewhere/tree'}):
            self.assertEqual(config_store.tool_root(), Path('/somewhere/tree'))

    def test_unset_infers_from_this_file_up_to_the_repo_root(self):
        os.environ.pop('NX2A_REPO', None)
        self.assertEqual(config_store.tool_root(), REPO)

    def test_unset_with_no_tree_around_is_none(self):
        os.environ.pop('NX2A_REPO', None)
        fake = Path(self.folder.name) / 'elsewhere' / 'porter' / 'config_store.py'
        fake.parent.mkdir(parents=True)
        fake.write_text('# not really the module\n', encoding='utf-8')
        with mock.patch.object(config_store, '__file__', str(fake)):
            self.assertIsNone(config_store.tool_root())

    def test_unset_infers_through_the_frozen_internal_layer(self):
        """In an AppImage the bundled porter's __file__ sits under _internal/ one level
        below the package root: the walk-up still finds the tree."""
        os.environ.pop('NX2A_REPO', None)
        pkg = Path(self.folder.name) / 'AppDir'
        fake = pkg / '_internal' / 'porter' / 'config_store.pyc'
        fake.parent.mkdir(parents=True)
        fake.write_text('', encoding='utf-8')
        (pkg / 'porter').mkdir()
        (pkg / 'nxnative').mkdir()
        with mock.patch.object(config_store, '__file__', str(fake)):
            self.assertEqual(config_store.tool_root(), pkg.resolve())


class TheStagedReexecGuard(unittest.TestCase):
    """nx2arm.py's _prepare_engine must not overwrite the stage's NX2A_NXNATIVE: the
    staged re-exec (config build) points it at the staged tree, and a re-copy of the
    package engine would silently drop the config's overlay."""

    def load_nx2arm(self):
        path_before = list(sys.path)
        modules_before = set(sys.modules)
        spec = importlib.util.spec_from_file_location(
            'nx2a_nx2arm_entry', REPO / 'packaging/arm-linux/nx2arm.py')
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        finally:
            sys.path[:] = path_before
            for name in set(sys.modules) - modules_before:
                loaded = sys.modules.get(name)
                if loaded is not None and getattr(loaded, '__file__', None) and \
                        'packaging/arm-linux' in str(loaded.__file__):
                    del sys.modules[name]
        return module

    def test_the_guard_keeps_the_staged_engine(self):
        nx2arm = self.load_nx2arm()
        env = mock.patch.dict(os.environ, {'NX2A_STAGED_TREE': '/tmp/opencode/stage'})
        env.start()
        self.addCleanup(env.stop)
        with mock.patch('launcher.appimage.prepare') as prepare:
            nx2arm._prepare_engine(Path('/nonexistent-pkg'))
        prepare.assert_not_called()   # early return: the stage env survives

    def test_without_the_stage_prepare_runs(self):
        nx2arm = self.load_nx2arm()
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop('NX2A_STAGED_TREE', None)
        os.environ.pop('APPIMAGE', None)   # not in an AppImage: prepare is a no-op
        with mock.patch('launcher.appimage.prepare', return_value=None) as prepare:
            nx2arm._prepare_engine(Path('/nonexistent-pkg'))
        prepare.assert_called_once()


class TheSettingsList(unittest.TestCase):
    """The settings page's rows: edge through read_edge, the imported ones through
    list_imported, and the delete removes only the folder it names."""

    def test_read_edge_draws_the_apps_line(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(configs.read_edge(root))            # no folder
            broken = Path(root) / 'edge'
            broken.mkdir()
            (broken / 'manifest.json').write_text('{not json', encoding='utf-8')
            self.assertIsNone(configs.read_edge(root))            # a broken manifest
            make_config(root, 'edge', game='', title='edge')
            row = configs.read_edge(root)
            self.assertEqual(row['name'], 'edge')
            self.assertEqual(row['title'], 'edge')

    def test_list_imported_skips_edge_and_junk(self):
        with tempfile.TemporaryDirectory() as root:
            make_config(root, f'{TID}--fix', game=TID, description='the fix')
            make_config(root, 'edge', game='')
            (Path(root) / 'random-folder').mkdir()
            rows = configs.list_imported(root)
            self.assertEqual([r['name'] for r in rows], [f'{TID}--fix'])
            self.assertEqual(rows[0]['description'], 'the fix')

    def test_the_delete_removes_only_its_own_folder(self):
        with tempfile.TemporaryDirectory() as root:
            mine = make_config(root, f'{TID}--fix', game=TID)
            other = make_config(root, f'{OTHER_TID}--fix', game=OTHER_TID)
            self.assertTrue(configs.delete_config(mine))
            self.assertFalse(mine.exists())
            self.assertTrue(other.exists())
            self.assertFalse(configs.delete_config(mine))   # already gone


class ThePackaging(unittest.TestCase):
    """The frozen chain stages configs/edge: a ready folder through --edge-config, the
    generator (devtools/build_edge_config.py's CLI contract) otherwise, and a warning —
    never a failed build — when neither is there."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.appdir = Path(self.folder.name) / 'AppDir'
        self.appdir.mkdir()
        self.work = Path(self.folder.name) / 'work'
        self.work.mkdir()
        self._path = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), self._path))

    def args(self, **kw):
        base = {'edge_config': None, 'edge_base': 'arm', 'edge_ref': 'arm-quick'}
        base.update(kw)
        return SimpleNamespace(**base)

    def test_a_ready_folder_is_staged(self):
        source = make_config(self.folder.name, 'edge', game='')
        frozen.stage_edge_config(self.appdir, self.args(edge_config=source), self.work)
        self.assertTrue((self.appdir / 'configs/edge/manifest.json').is_file())
        self.assertTrue((self.appdir / 'configs/edge/overlay/nxnative/dm/host/hle.c').is_file())

    def test_a_ready_folder_that_is_no_config_stops_the_build(self):
        empty = Path(self.folder.name) / 'not-a-config'
        empty.mkdir()
        with self.assertRaises(SystemExit):
            frozen.stage_edge_config(self.appdir, self.args(edge_config=empty), self.work)

    def test_the_generator_is_called_by_its_contract(self):
        """No --edge-config: the build runs devtools/build_edge_config.py with
        --base/--edge/--out (a fake one here, so the test needs no git refs)."""
        repo = Path(self.folder.name) / 'repo'
        (repo / 'devtools').mkdir(parents=True)
        (repo / 'devtools' / 'build_edge_config.py').write_text(
            'import argparse, hashlib, json\n'
            'from pathlib import Path\n'
            'ap = argparse.ArgumentParser()\n'
            'ap.add_argument("--base"); ap.add_argument("--edge")\n'
            'ap.add_argument("--out"); ap.add_argument("--skip-empty", action="store_true")\n'
            'a = ap.parse_args()\n'
            'out = Path(a.out)\n'
            '(out / "overlay/nxnative/dm").mkdir(parents=True)\n'
            'data = b"generated edge\\n"\n'
            '(out / "overlay/nxnative/dm/edge.c").write_bytes(data)\n'
            'man = {"schema": "nx2a.config.v2", "game": "", "title": "edge", "description": "",\n'
            '       "source": "generated:test", "base_code_version": "0@test",\n'
            '       "created_at": "2026-01-01T00:00:00", "updated_at": "2026-01-01T00:00:00",\n'
            '       "files": {"overlay/nxnative/dm/edge.c": hashlib.sha256(data).hexdigest()},\n'
            '       "base_refs": {}}\n'
            '(out / "manifest.json").write_text(json.dumps(man))\n',
            encoding='utf-8')
        original = frozen.ROOT
        frozen.ROOT = repo
        self.addCleanup(lambda: setattr(frozen, 'ROOT', original))
        frozen.stage_edge_config(self.appdir, self.args(), self.work)
        self.assertEqual((self.appdir / 'configs/edge/overlay/nxnative/dm/edge.c').read_bytes(),
                         b'generated edge\n')

    def test_a_checkout_without_the_generator_warns_and_carries_no_edge(self):
        repo = Path(self.folder.name) / 'repo'
        repo.mkdir()   # no devtools/build_edge_config.py in it
        original = frozen.ROOT
        frozen.ROOT = repo
        self.addCleanup(lambda: setattr(frozen, 'ROOT', original))
        frozen.stage_edge_config(self.appdir, self.args(), self.work)   # no SystemExit
        self.assertFalse((self.appdir / 'configs').exists())


if __name__ == '__main__':
    unittest.main()
