# SPDX-License-Identifier: GPL-3.0-only
import contextlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import desktop_focus as helper


class PointerRecheck(unittest.TestCase):
    def test_move_after_warning(self):
        for phase in ('check','baseline'):
            channel,desk=Mock(),Mock()
            desk.pointer.side_effect=['inside','inside','outside']
            with patch('desktop_focus.time.sleep'):
                self.assertEqual(helper.pointer_check(channel,desk,phase),'outside')
            channel.sendall.assert_called_once_with(b'W')
            self.assertEqual(desk.pointer.call_count,3)

    def test_timeout(self):
        channel,desk=Mock(),Mock()
        desk.pointer.return_value='inside'
        with patch('desktop_focus.time.monotonic',side_effect=[0,1,10]),patch('desktop_focus.time.sleep'):
            self.assertEqual(helper.pointer_check(channel,desk,'check'),'inside')
        self.assertEqual(desk.pointer.call_count,2)

    def test_no_polling_in_measurement(self):
        for state in ('inside','outside','unknown'):
            channel,desk=Mock(),Mock()
            desk.pointer.return_value=state
            self.assertEqual(helper.pointer_check(channel,desk,'measure'),state)
            channel.sendall.assert_not_called()
            desk.pointer.assert_called_once()

    def test_move_during_focus(self):
        for mode in ('legacy','persistent'):
            channel,desk=Mock(),Mock()
            channel.recv.side_effect=[b'G',b'']
            desk.token.side_effect=lambda app: 'test-'+app
            desk.pointer.side_effect=['inside','inside','outside']
            desk.session.return_value=contextlib.nullcontext()
            desk.mode=mode
            desk.snapshot.return_value=None
            desk.setup_ms=desk.unload_ms=desk.load_ms=1
            desk.received_ns=0
            def switch(app):
                desk.dispatch_ns=desk.received_ns+250000000
                desk.received_ns=desk.dispatch_ns+2000000
                return 2
            desk.focus.side_effect=switch
            with tempfile.TemporaryDirectory() as tmp,patch('desktop_focus.subprocess.Popen'),patch(
                    'desktop_focus.time.monotonic',side_effect=[0,1,10]),patch(
                    'desktop_focus.time.sleep'),patch('desktop_focus.background',return_value=contextlib.nullcontext()):
                helper.serve(channel,desk,Path(tmp),0,8,mode,'fixed',1404,'normal','check')
            messages=[call.args[0] for call in channel.sendall.call_args_list]
            self.assertEqual(messages[:2],[b'W',b'I'])
            meta=json.loads(messages[-1])['diagnostics']
            self.assertEqual((meta['pointer'],meta['pointer_end']),('inside','outside'))
            desk.close_windows.assert_called_once()
