# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
import pairwise
import tui


class PairTests(unittest.TestCase):
    def compare(self, a, b, method=4, metric='schbench_wakeup_p99_us'):
        return pairwise.compare([dict(workload='schbench-75',metric=metric,
            governor=g,scored=True,values=v) for g,v in [('menu',a),('teo',b)]],method)

    def test_states(self):
        for outcome, values in [('Consistent lead',[4,4,4]),('Within tolerance',[8,12,10]),
                                ('Mixed',[7,8,10]),('Reversal',[7,10,13]),('Incomplete',[7,None,13])]:
            self.assertEqual(self.compare([10]*3,values)[0]['state'],outcome)

    def test_historical_and_short(self):
        self.assertEqual(self.compare([10]*3,[4]*3,3)[0]['state'],'Within tolerance')
        self.assertFalse(self.compare([10]*2,[4]*2))

    def test_throughput(self):
        row=self.compare([100]*3,[80]*3,metric='hashes_per_s')[0]
        self.assertEqual((row['leader'],row['gaps'],row['bands']),('menu',[20]*3,[2]*3))

    def test_selection_order(self):
        with patch('tui.menu',side_effect=[2,0,0,1,0,3]):
            self.assertEqual(tui.select_runs(None,dict(a='a',b='b',c='c')),['c','b','a'])

    def test_short_selection(self):
        with patch('tui.menu',side_effect=[1,0,3,0,None]):
            self.assertIsNone(tui.select_runs(None,dict(a='a',b='b',c='c')))

    def test_root_open_blocked(self):
        with patch('tui.os.geteuid',return_value=0),self.assertRaises(PermissionError):
            tui.open_html(None)

    def test_calibration_launch(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/'config.json').write_text('{"governors":["menu"]}')
            (base/'available_governors').write_text('menu')
            for name,version in [('older','old'),('source',tui.VERSION)]:
                run=base/'results'/name
                run.mkdir(parents=True)
                m=dict(cpu='test',version=version,config=dict(rounds=3))
                (run/'manifest.json').write_text(json.dumps(m))
            self.assertEqual(list(tui.run_choices(base/'results',True)),[run])
            with patch.multiple(tui,BASE=base,SYS=base,GOV=base/'available_governors'), \
                 patch('tui.menu',side_effect=[0,6,1,7,0]):
                args=tui.setup(None)
            self.assertEqual(args[-2:],['--calibration-from',str(run)])

    def test_saved_analysis_names(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/'stability.json').write_text('{"mode":"Within run","runs":1,"method":4,"counts":{},"profiles":{},"notes":[]}')
            for filename in ('index.html','stability.html'):
                (folder/filename).touch()
                with patch('tui.menu',side_effect=[1,2]),patch('tui.open_html') as opened:
                    tui.show_analysis(None,folder)
                    opened.assert_called_once_with(folder/filename)
