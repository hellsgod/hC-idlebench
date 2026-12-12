# SPDX-License-Identifier: GPL-3.0-only
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import idlebench as runner
from ownership import publisher


class CyclicTests(unittest.TestCase):
    def test_histogram(self):
        log = """# Histogram
000001 00090 00009
000007 00000 00001
# Max Latencies: 00001 00007
# Histogram Overflows: 00000 00000
"""
        row = {}
        runner.parse_cyclic(log, row)
        self.assertEqual(row['cyclic_p99_us'], 1)
        self.assertEqual(row['cyclic_p99.9_us'], 7)
        self.assertEqual(row['cyclic_max_us'], 7)
        self.assertEqual(row['cyclic_samples'], 100)

    def test_empty(self):
        for log in ('', '# Histogram\n001 000 000', 'T: 0 Min: 1'):
            with self.assertRaises(ValueError):
                runner.parse_cyclic(log, {})

    def test_overflow(self):
        row = {}
        runner.parse_cyclic('1 99\n# Histogram Overflows: 1', row)
        self.assertEqual(row['cyclic_overflow'], 1)
        self.assertNotIn('cyclic_p99.9_us', row)


class SamplingTests(unittest.TestCase):
    def setUp(self):
        for name in ('thermal', 'rapl', 'command', 'snapshot','supply_paths'):
            p = patch.object(runner, name, return_value=())
            setattr(self, name, p.start())
            self.addCleanup(p.stop)

    def test_no_supplies(self):
        row = {}
        with patch.object(runner.threading, 'Thread') as thread:
            runner.measure(['sleep','1'], Path('.'), 15, row)
            thread.assert_not_called()
        self.assertEqual(row['power_sampling_enabled'], 0)
        self.assertEqual(self.supply_paths.call_count, 2)
        self.assertEqual(self.snapshot.call_count, 2)

    def test_ac_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            online = Path(tmp)/'online'
            online.write_text('1')
            self.supply_paths.return_value = (online,)
            self.command.side_effect = lambda *args: online.write_text('0')
            row = {}
            power = runner.measure([], Path(tmp), 15, row)[2]
            self.assertEqual(row['power_sampling_enabled'], 1)
            self.assertEqual([x[str(online)] for x in power], ['1','0'])

    def test_stop_on_error(self):
        self.supply_paths.return_value = (Path('missing'),)
        self.command.side_effect = subprocess.CalledProcessError(1, [])
        with patch.object(runner.threading, 'Thread') as thread:
            with self.assertRaises(subprocess.CalledProcessError):
                runner.measure([], Path('.'), 15, {})
            thread.return_value.join.assert_called_once()


class PublishTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.stage = Path(temp.name)/'stage'
        self.dest = Path(temp.name)/'out'
        self.stage.mkdir()
        self.dest.mkdir()

    @staticmethod
    def user(args, **kwargs):
        subprocess.run(args, check=True, **kwargs)

    def test_incremental_and_full(self):
        send = publisher(self.stage, self.dest, self.user, False)
        name = Path('r01-menu-idle')/'result.json'
        (self.stage/name).parent.mkdir()
        (self.stage/name).write_text('one')
        (self.stage/'summary.txt').write_text('abc')
        send()
        self.assertEqual((self.dest/name).read_text(), 'one')
        (self.dest/name).write_text('sentinel')
        (self.stage/'summary.txt').write_text('xyz')
        (self.stage/'-odd name\n').write_text('ok')
        send()
        self.assertEqual((self.dest/name).read_text(), 'sentinel')
        self.assertEqual((self.dest/'summary.txt').read_text(), 'xyz')
        self.assertEqual((self.dest/'-odd name\n').read_text(), 'ok')
        send(full=True)
        self.assertEqual((self.dest/name).read_text(), 'one')

    def test_resume_and_retry(self):
        (self.stage/'existing').write_text('old')
        attempts = []
        def user(args, **kwargs):
            attempts.append(1)
            if len(attempts)==1:
                raise RuntimeError('simulated transfer failure')
            self.user(args, **kwargs)
        send = publisher(self.stage, self.dest, user, True)
        send()
        self.assertFalse(attempts)
        (self.stage/'new').write_text('test')
        with self.assertRaises(RuntimeError):
            send()
        send()
        self.assertFalse((self.dest/'existing').exists())
        self.assertEqual((self.dest/'new').read_text(),'test')
