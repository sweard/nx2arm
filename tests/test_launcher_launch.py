"""How a game is started: the script, and the executable it runs."""
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from launcher import launch, library, settings   # noqa: E402


def make_game(root, with_exe=True, exe_name='Mario'):
    """A data pack with (or without) its own executable."""
    pack = Path(root) / '0100000000010000'
    pack.mkdir(parents=True, exist_ok=True)
    # the porter's manifest names the executable by its path in the pack (porter/datapack.py: "exe": "host/dmhost")
    exe_field = f', "exe": "{exe_name}"' if with_exe else ''
    (pack / 'nx2a-data.json').write_text(
        '{"title_id": "0100000000010000", "name": "Mario", "version": "1.0"' + exe_field + '}', encoding='utf-8')
    (pack / 'mods').mkdir()   # the porter's pack keeps the rewritten modules there
    if with_exe:
        exe = pack / exe_name
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text('#!/bin/sh\n', encoding='utf-8')
        exe.chmod(0o755)
    return library.game_of(pack)


def shell_mods_path(game):
    # Git Bash and native Windows Python spell the same directory differently.
    return subprocess.check_output(['sh', '-c', 'cd "$1" && pwd', 'sh', str(game.path / 'mods')], text=True).strip()


class Script(unittest.TestCase):
    def test_the_script_runs_the_game_with_its_data_root(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            script = launch.write_script(game)
            text = script.read_text(encoding='utf-8')
            self.assertIn('Mario', text)
            self.assertIn('DM_ROOT="$dir"', text)
            self.assertIn('cd "$dir"', text)
            self.assertIn('DM_ROOT="$dir" exec "$exe" "$dir/mods"', text)   # the host's argv[1] is the folder with the rewritten modules
            self.assertTrue(os.access(script, os.X_OK))

    def test_the_ordinary_entry_pins_no_video_driver(self):
        """The desktop entry lets SDL pick Wayland or X11 after the desktop: no
        SDL_VIDEODRIVER, no WAYLAND_DISPLAY meddling, no gamescope switches — those
        belong to the gamescope entry alone."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            text = launch.write_script(game).read_text(encoding='utf-8')
            self.assertNotIn('SDL_VIDEODRIVER', text)
            self.assertNotIn('WAYLAND_DISPLAY', text)
            self.assertNotIn('GAMESCOPE_WSI', text)
            self.assertNotIn('XDG_SESSION_TYPE', text)

    def test_the_gamescope_entry_forces_x11(self):
        """The gamescope/Steam entry: X11 pinned, XDG_SESSION_TYPE=x11, WAYLAND_DISPLAY
        cleared — the session's own shape."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            text = launch.write_gamescope_script(game).read_text(encoding='utf-8')
            self.assertIn('export SDL_VIDEODRIVER=x11', text)
            self.assertIn('export XDG_SESSION_TYPE=x11', text)
            self.assertIn('unset WAYLAND_DISPLAY', text)

    def test_the_gamescope_entry_falls_back_only_when_frog_is_active(self):
        """DISABLE_GAMESCOPE_WSI is set only when gamescope's own marker says the FROG
        layer is active for this client; the entry never forces ENABLE_GAMESCOPE_WSI."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            text = launch.write_gamescope_script(game).read_text(encoding='utf-8')
            self.assertIn('[ "$ENABLE_GAMESCOPE_WSI" = 1 ] && export DISABLE_GAMESCOPE_WSI=1', text)
            self.assertNotIn('export ENABLE_GAMESCOPE_WSI', text)

    def test_the_gamescope_entry_shares_the_ordinary_start(self):
        """The gamescope entry sets its session environment and execs run.sh: the data
        root, the modules folder and the executable check exist exactly once, so the two
        entries cannot drift apart."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            steam_text = launch.write_gamescope_script(game).read_text(encoding='utf-8')
            self.assertIn('exec "$dir"/run.sh', steam_text)
            self.assertNotIn('DM_ROOT=', steam_text)   # the shared start is run.sh's
            self.assertNotIn('mods', steam_text)
            # and run.sh was written alongside, current
            self.assertTrue((game.path / library.WRAPPER).is_file())

    def test_the_gamescope_entry_runs_the_game_with_its_session_env(self):
        """End to end on a stub: the game sees the gamescope session environment, and the
        FROG fallback follows ENABLE_GAMESCOPE_WSI's actual state."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, exe_name='host/dmhost')
            game.exe_path.write_text(
                '#!/bin/sh\n'
                '{ printf \'SDL_VIDEODRIVER=%s\\n\' "$SDL_VIDEODRIVER";'
                ' printf \'XDG_SESSION_TYPE=%s\\n\' "$XDG_SESSION_TYPE";'
                ' printf \'WAYLAND_DISPLAY=%s\\n\' "${WAYLAND_DISPLAY-unset}";'
                ' printf \'DISABLE_GAMESCOPE_WSI=%s\\n\' "${DISABLE_GAMESCOPE_WSI-unset}";'
                ' printf \'argv1=%s\\n\' "$1"; } > "$DM_ROOT/seen.txt"\n',
                encoding='utf-8')
            script = launch.write_gamescope_script(game)
            env = dict(os.environ, WAYLAND_DISPLAY='wayland-0', DM_ROOT=str(game.path))
            env.pop('ENABLE_GAMESCOPE_WSI', None)
            env.pop('DISABLE_GAMESCOPE_WSI', None)
            out = subprocess.run(['sh', str(script)], capture_output=True, text=True,
                                 cwd='/', env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
            seen = (game.path / 'seen.txt').read_text(encoding='utf-8')
            self.assertIn('SDL_VIDEODRIVER=x11', seen)
            self.assertIn('XDG_SESSION_TYPE=x11', seen)
            self.assertIn('WAYLAND_DISPLAY=unset', seen)   # cleared: the variable is gone
            self.assertIn('DISABLE_GAMESCOPE_WSI=unset', seen)   # FROG not active: no fallback
            self.assertIn(f'argv1={shell_mods_path(game)}', seen)
            # FROG active (gamescope's marker set): the fallback kicks in
            env['ENABLE_GAMESCOPE_WSI'] = '1'
            out = subprocess.run(['sh', str(script)], capture_output=True, text=True,
                                 cwd='/', env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
            seen = (game.path / 'seen.txt').read_text(encoding='utf-8')
            self.assertIn('DISABLE_GAMESCOPE_WSI=1', seen)

    def test_the_ordinary_entry_runs_the_game_without_a_pinned_driver(self):
        """End to end on a stub: the ordinary entry leaves the video driver to SDL."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, exe_name='host/dmhost')
            game.exe_path.write_text(
                '#!/bin/sh\n'
                '{ printf \'SDL_VIDEODRIVER=%s\\n\' "${SDL_VIDEODRIVER-unset}";'
                ' printf \'argv1=%s\\n\' "$1"; } > "$DM_ROOT/seen.txt"\n',
                encoding='utf-8')
            script = launch.write_script(game)
            env = dict(os.environ, DM_ROOT=str(game.path))
            env.pop('SDL_VIDEODRIVER', None)
            out = subprocess.run(['sh', str(script)], capture_output=True, text=True,
                                 cwd='/', env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
            seen = (game.path / 'seen.txt').read_text(encoding='utf-8')
            self.assertIn('SDL_VIDEODRIVER=unset', seen)   # SDL picks after the desktop
            self.assertIn(f'argv1={shell_mods_path(game)}', seen)

    def test_the_executable_keeps_its_folder_in_the_pack(self):
        """The porter's pack keeps the host in host/ (the manifest says so); the script must not drop that."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, exe_name='host/dmhost')
            text = launch.write_script(game).read_text(encoding='utf-8')
            self.assertIn('exe="$dir"/host/dmhost', text)
            self.assertNotIn('exe="$dir"/dmhost', text)

    @unittest.skipUnless(os.name == 'posix', 'this executable scan uses POSIX execute bits')
    def test_an_executable_written_without_the_bit_gets_it(self):
        """An earlier porter copied the host into the pack without the executable bit."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            game.exe_path.chmod(0o644)
            self.assertFalse(os.access(game.exe_path, os.X_OK))
            script = launch.write_script(game)
            self.assertTrue(os.access(game.exe_path, os.X_OK))
            out = subprocess.run(['sh', str(script)], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0)

    def test_a_path_with_spaces_is_quoted(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, exe_name='my host/dm host')
            text = launch.write_script(game).read_text(encoding='utf-8')
            self.assertIn('exe="$dir"/' + shlex.quote('my host/dm host'), text)

    def test_a_pack_without_a_modules_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            (game.path / 'mods').rmdir()
            script = launch.write_script(game)
            out = subprocess.run(['sh', str(script)], capture_output=True, text=True)
            self.assertEqual(out.returncode, 1)
            self.assertIn('no mods folder', out.stderr)

    def test_the_script_runs_the_executable_with_the_modules_folder(self):
        """End to end on a stub: the script's own arguments, as the host receives them."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, exe_name='host/dmhost')
            game.exe_path.write_text('#!/bin/sh\nprintf \'%s\\n\' \"$@\" > \"$DM_ROOT/seen.txt\"\n', encoding='utf-8')
            script = launch.write_script(game)
            out = subprocess.run(['sh', str(script)], capture_output=True, text=True, cwd='/')
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual((game.path / 'seen.txt').read_text(encoding='utf-8'), shell_mods_path(game) + '\n')

    @unittest.skipUnless(os.name == 'posix', 'this executable scan uses POSIX execute bits')
    def test_a_game_without_an_executable_has_no_script(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, with_exe=False)
            with self.assertRaises(launch.NoExecutable):
                launch.write_script(game)

    def test_the_environment_carries_the_data_root(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            self.assertEqual(launch.environment(game)['DM_ROOT'], str(game.path))


class TheExecutable(unittest.TestCase):
    def test_the_game_finds_its_own_executable(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            self.assertEqual(game.exe_path, game.path / 'Mario')

    def test_the_manifest_can_name_it(self):
        with tempfile.TemporaryDirectory() as root:
            pack = Path(root) / '0100000000020000'
            pack.mkdir()
            (pack / 'nx2a-data.json').write_text(
                '{"title_id": "0100000000020000", "name": "Zelda", "exe": "Game"}', encoding='utf-8')
            exe = pack / 'Game'
            exe.write_text('#!/bin/sh\n', encoding='utf-8')
            exe.chmod(0o755)
            game = library.game_of(pack)
            self.assertEqual(game.exe_path, exe)

    @unittest.skipUnless(os.name == 'posix', 'this executable scan uses POSIX execute bits')
    def test_the_script_the_launcher_writes_is_not_the_game(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, with_exe=False)
            script = game.path / library.WRAPPER
            script.write_text('#!/bin/sh\n', encoding='utf-8')
            script.chmod(0o755)
            self.assertIsNone(game.exe_path)

    @unittest.skipUnless(os.name == 'posix', 'this executable scan uses POSIX execute bits')
    def test_a_game_without_an_executable_cannot_be_started(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, with_exe=False)
            with self.assertRaises(launch.NoExecutable):
                launch.start(game)

    def test_start_runs_the_ordinary_entry(self):
        """Run is always the direct one: the ordinary entry's script, the pack's
        folder as DM_ROOT in the environment."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, exe_name='host/dmhost')
            with mock.patch('subprocess.Popen') as popen:
                popen.return_value.pid = 4321
                launch.start(game)
            args, kwargs = popen.call_args
            self.assertEqual(args[0], [str(game.path / 'run.sh')])
            self.assertEqual(kwargs['env']['DM_ROOT'], str(game.path))
            self.assertEqual(kwargs['cwd'], str(game.path))

    @unittest.skipUnless(os.name == 'posix', 'starting the launcher script directly requires POSIX shebang execution')
    def test_start_end_to_end_through_the_script(self):
        """The whole path on a stub: start() → the entry script → the host with the
        modules folder as argv[1] and DM_ROOT on the pack."""
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root, exe_name='host/dmhost')
            game.exe_path.write_text(
                '#!/bin/sh\nprintf \'%s\\n\' "$1" > "$DM_ROOT/seen.txt"\n', encoding='utf-8')
            process = launch.start(game)
            self.assertEqual(process.wait(), 0)
            self.assertEqual((game.path / 'seen.txt').read_text(encoding='utf-8'),
                             shell_mods_path(game) + '\n')


class RunLogs(unittest.TestCase):
    """The run logs: one per run under the state directory, and the manage sheet's export."""

    def setUp(self):
        # The logs live under XDG state; the tests point it at a private folder, never
        # the player's real one.
        self.state = tempfile.TemporaryDirectory()
        self.addCleanup(self.state.cleanup)
        original = settings.STATE_DIR
        settings.STATE_DIR = Path(self.state.name)
        self.addCleanup(lambda: setattr(settings, 'STATE_DIR', original))

    def write_log(self, title_id, name, stamp, mtime=None):
        logs = launch.log_dir()
        logs.mkdir(parents=True, exist_ok=True)
        log = logs / f'{title_id}-{name}-{stamp}.log'
        log.write_bytes(f'run of {stamp}\n'.encode())
        if mtime is not None:
            os.utime(log, (mtime, mtime))
        return log

    def test_logs_for_picks_only_this_games_runs(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            older = self.write_log(game.title_id, 'Mario', '20260101-100000', mtime=1767225600)
            newer = self.write_log(game.title_id, 'Mario', '20260102-100000', mtime=1767312000)
            self.write_log('0100000000020000', 'Zelda', '20260101-100000')   # another game's
            self.assertEqual(launch.logs_for(game), [older, newer])   # oldest first

    def test_logs_for_a_game_without_logs_is_empty(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            self.assertEqual(launch.logs_for(game), [])

    def test_export_bundles_the_logs_into_one_zip(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            self.write_log(game.title_id, 'Mario', '20260101-100000', mtime=1767225600)
            self.write_log(game.title_id, 'Mario', '20260102-100000', mtime=1767312000)
            dest = Path(root) / 'exports'
            dest.mkdir()
            bundle = launch.export_logs(game, dest)
            self.assertIsNotNone(bundle)
            self.assertEqual(bundle.parent, dest)
            self.assertTrue(bundle.name.startswith(f'{game.title_id}-logs-'))
            with zipfile.ZipFile(bundle) as archive:
                self.assertEqual(sorted(archive.namelist()),
                                 [f'{game.title_id}-Mario-20260101-100000.log',
                                  f'{game.title_id}-Mario-20260102-100000.log'])
                self.assertEqual(archive.read(f'{game.title_id}-Mario-20260101-100000.log'),
                                 b'run of 20260101-100000\n')

    def test_export_without_logs_is_none(self):
        with tempfile.TemporaryDirectory() as root:
            game = make_game(root)
            dest = Path(root) / 'exports'
            dest.mkdir()
            self.assertIsNone(launch.export_logs(game, dest))
            self.assertEqual(list(dest.iterdir()), [])   # nothing half-made left behind


if __name__ == '__main__':
    unittest.main()
