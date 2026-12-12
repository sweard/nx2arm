"""The edge config generator (devtools/build_edge_config.py): the diff of two refs becomes a configs/edge
folder - the overlay carries what the device tool tree holds, the manifest follows porter's config_store
schema, and the self-check refuses a folder that does not add up. The refs live in a throwaway git repo
the test builds, so the suite runs on any checkout."""
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from devtools import build_edge_config as gen   # noqa: E402
from porter import config_store                  # noqa: E402


def sha256(text) -> str:
    data = text.encode() if isinstance(text, str) else text
    return hashlib.sha256(data).hexdigest()


class EdgeConfigTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / 'repo'
        self.repo.mkdir()
        self.env = dict(os.environ,
                        GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t',
                        GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t')
        self.git('init', '-q')
        self.git('config', 'core.autocrlf', 'false')

    def git(self, *args, date=None):
        env = dict(self.env)
        if date:
            env['GIT_AUTHOR_DATE'] = env['GIT_COMMITTER_DATE'] = date
        r = subprocess.run(['git', '-C', str(self.repo)] + list(args),
                           capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
        return r.stdout.decode().strip()

    def write(self, rel, text, mode=None):
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode())
        if mode:
            p.chmod(mode)

    def commit(self, message, date):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message, date=date)
        return self.git('rev-parse', 'HEAD')

    def a_repo(self):
        """A base commit and an edge commit over it, as the branches 'base' and 'edge' (built once)."""
        if getattr(self, '_built', None):
            return self._built
        self.write('porter/__init__.py', "__version__ = '9.9.9'\n")
        self.write('porter/pipeline.py', '# pipeline v1\n')
        self.write('nxnative/dm/android/gfx.c', 'int gfx; // v1\n')
        self.write('nxnative/dm/host/hle.c', 'int hle;\n')                      # never changes
        self.write('nxnative/dm/old.c', 'int old;\n')                          # the edge deletes it
        self.write('nxnative/dm/run.sh', '#!/bin/sh\n')                        # the edge makes it executable
        self.write('nxnative/dm/tools/DroidSansFallbackFull.ttf', 'font v1\n') # the staging skips it
        self.write('phone_tools/mem.py', '# mem v1\n')                         # an overlay may not carry it
        base = self.commit('base', '2026-11-01T10:00:00+00:00')
        self.git('branch', 'base', base)

        self.write('porter/pipeline.py', '# pipeline v2\n')
        self.write('nxnative/dm/android/gfx.c', 'int gfx; // v2\n')
        self.write('nxnative/dm/run.sh', '#!/bin/sh\n# v2\n', mode=0o755)
        self.write('nxnative/dm/gfx/tools/ue3.py', '# ue3\n')                  # added
        (self.repo / 'nxnative/dm/old.c').unlink()                             # deleted
        self.write('nxnative/dm/tools/DroidSansFallbackFull.ttf', 'font v2\n')
        self.write('phone_tools/mem.py', '# mem v2\n')
        self.write('nxnative/dm/games/0100AAAAAAAAAAAA/game.tsv', 't\n')       # a profile folder
        self.write('nxnative/dm/host/tests/t_x.c', 'int t;\n')                 # the staging skips tests
        self.write('nxnative/dm/android/out/junk.c', 'int junk;\n')            # build residue
        self.write('nxnative/dm/cache.pyc', 'bytecode\n')                      # a skipped suffix
        self.write('docs/guide.md', 'guide\n')                                 # outside the tool tree
        self.write('android/app/x.kt', '// app\n')                             # outside the tool tree
        edge = self.commit('edge', '2026-12-01T10:00:00+00:00')
        self.git('branch', 'edge', edge)
        self._built = (base, edge)
        return self._built

    def generate(self, out_name='out', **kw):
        self.a_repo()
        out = Path(self.temp.name) / out_name
        man = gen.generate(self.repo, 'base', 'edge', out, **kw)
        return out, man

    # ---- the overlay ----

    def test_the_overlay_carries_exactly_what_the_tool_tree_holds(self):
        out, man = self.generate()
        carried = {p.relative_to(out / 'overlay').as_posix() for p in (out / 'overlay').rglob('*') if p.is_file()}
        self.assertEqual(carried, {'porter/pipeline.py', 'nxnative/dm/android/gfx.c',
                                   'nxnative/dm/gfx/tools/ue3.py', 'nxnative/dm/run.sh'})
        # the overlay holds the edge content, byte for byte
        self.assertEqual((out / 'overlay/nxnative/dm/android/gfx.c').read_text(), 'int gfx; // v2\n')
        self.assertEqual((out / 'overlay/nxnative/dm/gfx/tools/ue3.py').read_text(), '# ue3\n')
        # the executable mode travels
        if os.name == 'posix':
            self.assertTrue((out / 'overlay/nxnative/dm/run.sh').stat().st_mode & stat.S_IXUSR)

    def test_base_plus_overlay_rebuilds_the_edge_tree(self):
        """The generator's own contract, asserted from the outside: over the carried paths, every file
        the edge has is either unchanged from the base or in the overlay with the edge's content."""
        out, _ = self.generate()
        base_tree, edge_tree = gen.tree(self.repo, 'base'), gen.tree(self.repo, 'edge')
        for path, (_, edge_sha) in edge_tree.items():
            if not path.startswith(gen.OVERLAY_ROOTS):
                continue   # phone_tools/ & co: reported as not carryable, never in the overlay
            target = out / 'overlay' / path
            if target.is_file():
                self.assertEqual(target.read_bytes(), gen.blob(self.repo, edge_sha), path)
            else:
                self.assertEqual(base_tree.get(path), (edge_tree[path]), path)

    # ---- the manifest ----

    def test_the_manifest_follows_the_config_schema(self):
        out, man = self.generate()
        self.assertEqual(man['schema'], 'nx2a.config.v2')
        self.assertEqual(man['title'], 'edge')
        self.assertEqual(man['game'], '')
        short = self.git('rev-parse', '--short=8', 'edge')
        self.assertEqual(man['base_code_version'], f'9.9.9@{short}')
        self.assertEqual(man['created_at'], '2026-12-01T10:00:00')   # the edge commit's time, UTC
        self.assertEqual(man['created_at'], man['updated_at'])
        # the per-file digests are the overlay files' own
        for rel, digest in man['files'].items():
            self.assertEqual(digest, sha256((out / rel).read_bytes()), rel)
        # the base refs: changed -> exact with the base digest, added -> absent, deleted -> exact (watched)
        refs = man['base_refs']
        self.assertEqual(refs['nxnative/dm/android/gfx.c'], {'state': 'exact', 'digest': sha256('int gfx; // v1\n')})
        self.assertEqual(refs['nxnative/dm/gfx/tools/ue3.py'], {'state': 'absent', 'digest': ''})
        self.assertEqual(refs['nxnative/dm/old.c'], {'state': 'exact', 'digest': sha256('int old;\n')})
        self.assertNotIn('nxnative/dm/old.c', [r.removeprefix('overlay/') for r in man['files']])

    def test_the_folder_reads_as_a_config_of_porters_own(self):
        """The consumer's own reader accepts it: schema, digest algorithm and the porter flag line up."""
        out, man = self.generate()
        read = config_store.read_manifest(out)
        self.assertTrue(read)
        self.assertEqual(config_store.digest_of(read['files']), config_store.config_digest(out))
        self.assertEqual(config_store.digest_of(read['files']), gen.digest_of(man['files']))
        self.assertTrue(config_store.touches_porter(out))   # the overlay carries porter/pipeline.py
        # the drift check against a tree that is still the base: nothing moved
        tool = Path(self.temp.name) / 'tooltree'
        for rel, body in (('nxnative/dm/android/gfx.c', 'int gfx; // v1\n'),
                          ('nxnative/dm/old.c', 'int old;\n'),
                          ('porter/pipeline.py', '# pipeline v1\n'),
                          ('nxnative/dm/run.sh', '#!/bin/sh\n')):
            f = tool / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(body.encode())
        self.assertEqual(config_store.drift(out, tool), [])
        # an "APK update" touching an overlaid file drifts, exactly as the app will read it
        (tool / 'nxnative/dm/android/gfx.c').write_text('int gfx; // upstream moved\n')
        self.assertEqual(config_store.drift(out, tool), ['nxnative/dm/android/gfx.c'])

    def test_a_rerun_writes_the_same_folder(self):
        out1, man1 = self.generate('out1')
        out2, man2 = self.generate('out2')
        self.assertEqual((out1 / 'manifest.json').read_bytes(), (out2 / 'manifest.json').read_bytes())
        files1 = {str(p.relative_to(out1)): p.read_bytes() for p in out1.rglob('*') if p.is_file()}
        files2 = {str(p.relative_to(out2)): p.read_bytes() for p in out2.rglob('*') if p.is_file()}
        self.assertEqual(files1, files2)

    # ---- the edges of the tool ----

    def test_the_self_check_catches_a_tampered_overlay(self):
        out, _ = self.generate()
        (out / 'overlay/nxnative/dm/android/gfx.c').write_text('int gfx; // tampered\n')
        with self.assertRaises(SystemExit):
            gen.check(self.repo, gen.tree(self.repo, 'base'), gen.tree(self.repo, 'edge'), out)

    def test_the_self_check_catches_a_missing_overlay_file(self):
        out, _ = self.generate()
        (out / 'overlay/nxnative/dm/gfx/tools/ue3.py').unlink()
        with self.assertRaises(SystemExit):
            gen.check(self.repo, gen.tree(self.repo, 'base'), gen.tree(self.repo, 'edge'), out)

    def test_an_unknown_ref_stops_the_run(self):
        self.a_repo()
        with self.assertRaises(SystemExit):
            gen.generate(self.repo, 'base', 'no-such-ref', Path(self.temp.name) / 'out')

    def test_the_out_guard_refuses_a_foreign_folder(self):
        self.a_repo()
        out = Path(self.temp.name) / 'out'
        out.mkdir()
        (out / 'keep.me').write_text('not yours\n')
        with self.assertRaises(SystemExit):
            gen.generate(self.repo, 'base', 'edge', out)

    def test_skip_empty_writes_nothing_when_the_base_is_the_edge(self):
        self.a_repo()
        out = Path(self.temp.name) / 'out'
        self.assertIsNone(gen.generate(self.repo, 'edge', 'edge', out, skip_empty=True))
        self.assertFalse(out.exists())
        # without the flag the same diff is an honest, empty config
        man = gen.generate(self.repo, 'edge', 'edge', out)
        self.assertEqual(man['files'], {})
        self.assertTrue((out / 'manifest.json').is_file())

    def test_a_symlink_cannot_be_carried(self):
        self.write('porter/__init__.py', "__version__ = '9.9.9'\n")
        self.write('nxnative/dm/real.c', 'int real;\n')
        base = self.commit('base', '2026-11-01T10:00:00+00:00')
        self.git('branch', 'base', base)
        os.symlink('real.c', self.repo / 'nxnative/dm/link.c')
        self.commit('edge', '2026-12-01T10:00:00+00:00')
        self.git('branch', 'edge', 'HEAD')
        with self.assertRaises(SystemExit):
            gen.generate(self.repo, 'base', 'edge', Path(self.temp.name) / 'out')


if __name__ == '__main__':
    unittest.main()
