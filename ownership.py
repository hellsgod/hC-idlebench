# SPDX-License-Identifier: GPL-3.0-only
"""Keep privileged writes in private staging; publish using caller privileges."""
import os, pathlib, tempfile, subprocess, sys, contextlib, tarfile

def inventory(stage):
    files = {}
    for path in stage.rglob('*'):
        if path.is_file():
            st = path.stat()
            files[path.relative_to(stage)] = (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    return files


def publisher(stage, destination, user, resume):
    previous = inventory(stage) if resume else {}

    def publish(full=False):
        nonlocal previous
        current = inventory(stage)
        changed = [name for name, stamp in current.items()
                   if full or previous.get(name) != stamp]
        if not changed:
            return
        # NUL-delimited relative names also handle spaces, newlines and leading dashes.
        # Transfer completion markers last. Only advance the checkpoint on success.
        changed.sort(key=lambda name: name.name == 'result.json')
        with tempfile.TemporaryFile() as listing:
            for name in changed:
                listing.write(os.fsencode(name) + b'\0')
            listing.seek(0)
            args = ['tar', '-C', str(stage), '-cf', '-', '--no-recursion', '--null', '-T', '-']
            with subprocess.Popen(args, stdin=listing, stdout=subprocess.PIPE) as proc:
                try:
                    user(['tar', '--no-same-owner', '--no-same-permissions',
                          '-C', str(destination), '-xf', '-'], stdin=proc.stdout)
                finally:
                    proc.stdout.close()
                if proc.wait():
                    raise RuntimeError('Result publication failed')
        previous = current
    return publish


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
        publish = publisher(stage, destination, user, resume)
        try: yield stage,publish
        finally: publish(full=True)
