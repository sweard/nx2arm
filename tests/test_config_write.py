"""config_write：AI 修复的落点——start 建或复用这局的工作配置，record 刷新清单（红线与基线）。"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'phone_tools'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from porter import config_store  # noqa: E402
import config_write  # noqa: E402

TID = '0100AAAA00000000'


def args(**kw):
    return mock.Mock(**kw)


class ConfigWriteTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tmp = Path(self.temp.name)
        self.tool = self.tmp / 'tool'
        self.configs = self.tmp / 'configs'
        (self.tool / 'nxnative/dm/android').mkdir(parents=True)
        (self.tool / 'nxnative/dm/android/gfx.c').write_bytes(b'int gfx;\n')
        self.configs.mkdir()
        self.env = mock.patch.dict(os.environ, {'NX2A_REPO': str(self.tool),
                                                'NX2A_HOME': str(self.tmp / 'home'),
                                                'NX2A_CONFIGS': str(self.configs)}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)

    def start(self, **kw):
        kw.setdefault('game', TID)
        kw.setdefault('title', '')
        kw.setdefault('description', '')
        kw.setdefault('new', False)
        return config_write.cmd_start(args(**kw))

    def record(self, name):
        return config_write.cmd_record(args(config=name))

    def a_change(self, rel='nxnative/dm/android/gfx.c', text='int gfx; // fixed\n'):
        """修复阶段的那一步：共享文件以完整副本落 overlay/（配置文件夹里，不动工具树）"""
        folder = next(p for p in self.configs.iterdir() if p.is_dir() and '--' in p.name)
        dst = folder / 'overlay' / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text)
        return folder

    def work_folder(self):
        """这局的工作配置文件夹（跳过串行锁等非配置项）。"""
        return next(p for p in self.configs.iterdir() if p.is_dir() and '--' in p.name)

    def lock(self):
        return json.loads((self.configs / '.fix-lock.json').read_text(encoding='utf-8'))

    def test_start_creates_a_working_config(self):
        out = self.start()
        self.assertFalse(out['reused'])
        folder = self.configs / out['config']
        man = config_store.read_manifest(folder)
        self.assertEqual(man['schema'], config_store.SCHEMA)
        self.assertEqual(man['game'], TID)
        self.assertEqual(man['source'], 'ai-fix')
        from porter import __version__
        self.assertEqual(man['base_code_version'], __version__)   # 工具树不是 git 检出：只有版本号
        self.assertEqual(man['files'], {})

    def test_start_reuses_the_games_latest_config(self):
        first = self.start()
        again = self.start()
        self.assertTrue(again['reused'])
        self.assertEqual(again['config'], first['config'])
        self.assertEqual(len([p for p in self.configs.iterdir() if p.is_dir() and '--' in p.name]), 1)

    def test_start_new_forces_a_second_config(self):
        self.start()
        second = self.start(new=True)
        self.assertFalse(second['reused'])
        self.assertEqual(len([p for p in self.configs.iterdir() if p.is_dir() and '--' in p.name]), 2)

    def test_start_refuses_a_bad_title_id(self):
        with self.assertRaises(SystemExit):
            self.start(game='not-a-tid')

    def test_record_refreshes_the_manifest(self):
        self.start()
        self.a_change()
        out = self.record(self.work_folder().name)
        self.assertEqual(out['files'], 1)
        man = config_store.read_manifest(self.work_folder())
        rel = f'overlay/nxnative/dm/android/gfx.c'
        self.assertIn(rel, man['files'])
        # 基线 = 工具树当前值（修复没碰工具树，它就是真原件）：exact
        self.assertEqual(man['base_refs']['nxnative/dm/android/gfx.c']['state'], 'exact')

    def test_record_keeps_the_first_baseline(self):
        import hashlib
        self.start()
        self.a_change()
        name = self.work_folder().name
        self.record(name)
        # 工具树后来被 APK 更新动了：再 record，首录的基线不走（漂移检查靠它）
        (self.tool / 'nxnative/dm/android/gfx.c').write_text('int gfx; // apk update\n')
        self.record(name)
        man = config_store.read_manifest(self.configs / name)
        self.assertEqual(man['base_refs']['nxnative/dm/android/gfx.c']['digest'],
                         hashlib.sha256(b'int gfx;\n').hexdigest())
        moved = config_store.drift(self.configs / name, self.tool)
        self.assertEqual(moved, ['nxnative/dm/android/gfx.c'])

    def test_record_syncs_the_case_document_into_the_config(self):
        self.start()
        self.a_change()
        # 案卷目录的攻关文档（诊断阶段写的工作副本）
        case = self.tmp / 'home' / 'gamespec' / TID
        case.mkdir(parents=True)
        (case / 'spec.md').write_text('# the case\n')
        out = self.record(self.work_folder().name)
        self.assertTrue(out['spec'])
        self.assertEqual((self.work_folder() / 'spec.md').read_text(), '# the case\n')
        # spec.md 不是内容文件：不进清单摘要
        man = config_store.read_manifest(self.work_folder())
        self.assertNotIn('spec.md', man['files'])

    def test_record_without_a_case_document_reports_no_spec(self):
        self.start()
        self.a_change()
        out = self.record(self.work_folder().name)
        self.assertFalse(out['spec'])

    def test_start_takes_the_fix_lock_and_another_game_queues(self):
        self.start()
        self.assertEqual(self.lock()['game'], TID)
        with self.assertRaises(SystemExit):   # 别局在修：busy，委托排队
            self.start(game='0100BBBB00000000')

    def test_the_lock_is_reentrant_for_the_same_game(self):
        self.start()
        out = self.start()   # 一局的多步修复共一把锁
        self.assertTrue(out['reused'])

    def test_done_releases_the_lock(self):
        self.start()
        config_write.cmd_done(args(game=TID))
        self.assertFalse((self.configs / '.fix-lock.json').exists())
        out = self.start(game='0100BBBB00000000')   # 放锁后下一局立即开工
        self.assertFalse(out['reused'])

    def test_a_stale_lock_is_taken_over(self):
        self.start()
        lock = self.lock()
        lock['beat'] = '2000-01-01T00:00:00'   # 心跳断了两个小时以上：会话崩了
        (self.configs / '.fix-lock.json').write_text(json.dumps(lock), encoding='utf-8')
        out = self.start(game='0100BBBB00000000')
        self.assertFalse(out['reused'])
        self.assertEqual(self.lock()['game'], '0100BBBB00000000')

    def test_record_beats_the_lock(self):
        self.start()
        self.a_change()
        lock = self.lock()
        lock['beat'] = '2000-01-01T00:00:00'
        (self.configs / '.fix-lock.json').write_text(json.dumps(lock), encoding='utf-8')
        self.record(next(p.name for p in self.configs.iterdir() if p.is_dir() and '--' in p.name))
        self.assertNotEqual(self.lock()['beat'], '2000-01-01T00:00:00')   # 心跳续上了

    def test_record_refuses_a_red_line(self):
        self.start()
        self.a_change('nxnative/dm/android/prod.keys')
        with self.assertRaises(SystemExit):
            self.record(self.work_folder().name)

    def test_record_refuses_an_unknown_config(self):
        with self.assertRaises(SystemExit):
            self.record(f'{TID}--20990101-000000')

    def test_record_refuses_an_overlay_outside_the_allowed_roots(self):
        self.start()
        self.a_change('docs/readme.md')
        with self.assertRaises(SystemExit):
            self.record(self.work_folder().name)


if __name__ == '__main__':
    unittest.main()
