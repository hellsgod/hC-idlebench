# SPDX-License-Identifier: GPL-3.0-only
"""Keep privileged writes in private staging; publish using caller privileges."""
import os, pathlib, tempfile, subprocess, sys, contextlib, tarfile, shutil

@contextlib.contextmanager
def output_workspace(destination, resume):
    uid=int(os.environ.get('SUDO_UID','0')); gid=int(os.environ.get('SUDO_GID','0'))
    if not uid:
        yield destination, lambda: None
        return
    # No privileged writes or chown into a caller-controlled directory.
    def user(args, **kw):
        return subprocess.run(args, user=uid, group=gid, extra_groups=[], check=True, **kw)
    with tempfile.TemporaryDirectory(prefix='hc-idlebench-',dir='/var/tmp') as tmp:
        stage=pathlib.Path(tmp)
        try:
            user([sys.executable,'-c','import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.mkdir(parents=True,exist_ok=True); assert sys.argv[2]=="1" or not any(p.iterdir()), "Output must be empty"',str(destination),str(int(resume))])
        except subprocess.CalledProcessError as e:
            raise SystemExit(f"Cannot prepare output directory {destination} as invoking user. Check ownership, permissions and whether the directory is empty.") from e
        if resume:
            archive=stage/'import.tar'
            with archive.open('wb') as f: user(['tar','-C',str(destination),'-cf','-','.'],stdout=f)
            with tarfile.open(archive) as t:
                seen=set()
                for m in t.getmembers():
                    name=pathlib.PurePosixPath(m.name)
                    if name in seen: raise RuntimeError('Duplicate resume archive member')
                    seen.add(name)
                    if not (m.isfile() or m.isdir()) or '..' in pathlib.PurePosixPath(m.name).parts or m.name.startswith('/') or pathlib.PurePosixPath(m.name)==pathlib.PurePosixPath('import.tar'): raise RuntimeError('Unsafe resume archive')
                    if m.isdir(): m.mode=0o700
                    else: m.mode=0o600
                    t.extract(m,stage,filter='data')
            archive.unlink()
            stage.chmod(0o700)
        def publish():
            # Archive is generated from private staging, extracted as the user.
            p=subprocess.Popen(['tar','-C',str(stage),'-cf','-','.'],stdout=subprocess.PIPE)
            try: user(['tar','--no-same-owner','--no-same-permissions','-C',str(destination),'-xf','-'],stdin=p.stdout)
            finally: p.stdout.close(); rc=p.wait()
            if rc: raise RuntimeError('Result publication failed')
        try: yield stage,publish
        finally: publish()
