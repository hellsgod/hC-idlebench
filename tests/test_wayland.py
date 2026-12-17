# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import desktop


class DisplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sockets = {'wayland-1':1000}
        for name in ('wayland-0','wayland-1','wayland-1.lock','bus'):
            (self.root/name).touch()
        def info(path):
            if path.name in self.sockets:
                return SimpleNamespace(st_uid=self.sockets[path.name],st_mode=stat.S_IFSOCK)
            return path.stat()
        for mock in (patch.object(desktop,'session',return_value=(1000,self.root)),
                     patch.object(Path,'lstat',info),patch.dict(os.environ,{},clear=True)):
            mock.start()
            self.addCleanup(mock.stop)

    def test_sudo_without_display(self):
        self.assertEqual(desktop.resolve_display(),'wayland-1')

    def test_multiple_sessions(self):
        self.sockets['wayland-0']=1000
        with self.assertRaisesRegex(ValueError,'wayland-0, wayland-1'):
            desktop.resolve_display()
        os.environ['WAYLAND_DISPLAY']='wayland-1'
        self.assertEqual(desktop.resolve_display(),'wayland-1')
        self.assertEqual(desktop.resolve_display('wayland-0'),'wayland-0')

    def test_unknown_owner(self):
        self.sockets['wayland-1']=1234
        with self.assertRaisesRegex(ValueError,'found none'):
            desktop.resolve_display()

    def test_explicit_missing(self):
        with self.assertRaisesRegex(ValueError,'unavailable'):
            desktop.resolve_display('wayland-0')

    def test_custom_socket(self):
        self.sockets['plasma-test']=1000
        os.environ['WAYLAND_DISPLAY']=str(self.root/'plasma-test')
        self.assertEqual(desktop.resolve_display(),'plasma-test')


class RuntimeTests(unittest.TestCase):
    def test_runtime(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'XDG_RUNTIME_DIR':tmp}):
            if os.geteuid():
                self.assertEqual(desktop.session(),(os.geteuid(),Path(tmp)))
