# SPDX-License-Identifier: GPL-3.0-only
import unittest

import export_results
import report
import report_view


class Header(unittest.TestCase):
    def test_model(self):
        name='AMD Ryzen 7 8845HS w/ Radeon 780M Graphics'
        self.assertTrue(export_results.cpu_field('model name',name))
        self.assertFalse(export_results.cpu_field('model name','/home/user'))
        self.assertFalse(export_results.cpu_field('vendor_id',name))
        for text in ('model name: '+name,'processor: 0\nmodel name\t: '+name+'\nstepping: 2'):
            self.assertEqual(report.cpu_label(text),name)
            self.assertIn(name+' · Quick',report_view.mast(report.cpu_label(text),'quick'))

    def test_missing_model(self):
        for text in ('model name:\nstepping: 2','vendor_id: AuthenticAMD',None):
            self.assertEqual(report.cpu_label(text),'CPU model unavailable')
