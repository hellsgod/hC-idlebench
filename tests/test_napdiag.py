# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import napdiag
import idlebench

class NapTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        p=patch.object(napdiag,'NAP',self.root); p.start(); self.addCleanup(p.stop)
    def test_absent(self):
        self.assertEqual(napdiag.capture(),{})
        self.assertFalse(napdiag.config_changed({},{}))
    def test_manifest_and_snapshots(self):
        (self.root/'power_profile').write_text('auto\n'); (self.root/'prewake').write_text('1\n')
        (self.root/'stats').write_text('123')
        baseline=idlebench.metadata()['nap']; sample=napdiag.capture()
        self.assertEqual(baseline[str(self.root/'power_profile')],'auto')
        self.assertEqual(baseline[str(self.root/'prewake')],'1')
        self.assertFalse(napdiag.config_changed(baseline,sample,dict(sample,stats='456')))
        self.assertTrue(napdiag.config_changed(baseline,dict(sample,prewake='0')))
        self.assertTrue(napdiag.config_changed(baseline,{}))
        self.assertTrue(napdiag.config_changed({},sample))
    def test_partial(self):
        (self.root/'prewake').write_text('1')
        self.assertFalse(napdiag.config_changed(napdiag.configuration(),napdiag.capture()))
    def test_unreadable(self):
        (self.root/'prewake').mkdir()
        sample=napdiag.capture()
        self.assertEqual(sample['prewake'],napdiag.UNREADABLE)
        self.assertTrue(napdiag.config_changed(napdiag.configuration(sample),sample))
        self.assertTrue(napdiag.config_changed({},sample))
