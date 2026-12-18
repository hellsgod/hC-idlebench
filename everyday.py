# SPDX-License-Identifier: GPL-3.0-only
"""Repeatable local browser and file tasks inspired by hC-autofdo v1.5.1."""
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

WORK='desktop-everyday'
VERSION=3
TOOLKITS=('auto','gtk')
DEFAULT_TOOLKIT='gtk'
LANG_KEYS=('LANG','LANGUAGE','LC_MESSAGES','LC_ALL')


def language(env):
    return {key:env[key] for key in LANG_KEYS if isinstance(env.get(key),str)
            and re.fullmatch(r'[A-Za-z0-9_.@:+-]{1,256}',env[key])}


def context_label(toolkit,env):
    values=' · '.join(f'{k}={v}' for k,v in language(env).items())
    return 'Requested toolkit: '+toolkit+' · '+(values or 'No language variables supplied')
TARGETS=('dolphin','kate','browser')
BROWSERS=('brave','brave-browser','chromium')
OPERATIONS=('copy','search','archive','restore')
FILES=128
SIZE=32768
METRICS={'light_browser_launch_ms','light_focus_browser_ms'} | {
    'everyday_'+op+'_ms' for op in OPERATIONS}
EXTRA_SWITCHES=tuple(f'light_switch_{i}_ms' for i in range(9,13))


def browser(request='auto'):
    if request not in ('auto',*BROWSERS):
        raise ValueError('Unknown Desktop Everyday browser')
    for name in BROWSERS if request=='auto' else (request,):
        if shutil.which(name,path=os.defpath):
            return name
    raise ValueError('Desktop Everyday requires '+('brave, brave-browser or chromium' if request=='auto' else request))


def plan(round_no,check=False):
    pauses=[6,8,9,10,12,15]
    random.Random(1600+round_no).shuffle(pauses)
    steps=[]
    for block in range(5):
        steps.append(('idle',.3 if check else pauses[block]))
        if not check or block in (0,1):
            for app in TARGETS:
                steps.extend([('activate' if block else 'launch',app),('interact',app)])
        if block<4:
            steps.append(('files',OPERATIONS[block]))
    return steps+[('launch','konsole'),('wait_exit','konsole'),('idle',.3 if check else pauses[-1])]


def filename(i):
    return f'note-{i:03d}.txt'


def prepare(root,token,binary,toolkit=DEFAULT_TOOLKIT):
    source=root/'notes'
    source.mkdir()
    rng=random.Random(1600)
    for i in range(FILES):
        header=f'{i:03d} '+('scheduler' if i%4==0 else 'filesystem')+'\n'
        data=header.encode()+rng.randbytes(SIZE//2).hex().encode()
        (source/filename(i)).write_bytes(data[:SIZE])
    return browser_command(root,token,binary,toolkit)


def browser_command(root,token,binary,toolkit=DEFAULT_TOOLKIT):
    if toolkit not in TOOLKITS:
        raise ValueError('Unknown browser toolkit')
    for folder in ('profile','share','cache','state'):
        (root/folder).mkdir(mode=0o700)
    page=root/(token+'.html')
    page.write_text('<!doctype html><meta charset=utf-8><title>'+token+'</title>'
        '<style>body{max-width:56em;margin:3em auto;font:18px/1.6 sans-serif;background:#f2f5fa;color:#243140}'
        'article{padding:1em 2em;background:white;border-left:4px solid #398782;margin:1em}</style>'
        '<h1>Desktop Everyday · Project notes</h1>'+''.join(
        f'<article><h2>Note {i:03d}</h2><p>Review the timing, check the file list and compare '
        f'round {i%5+1} with the previous measurement.</p><progress max="100" value="{i%100}"></progress></article>'
        for i in range(256)),encoding='utf8')
    return [binary,'--user-data-dir='+str(root/'profile'),
            '--ozone-platform=wayland',*(['--ui-toolkit=gtk'] if toolkit=='gtk' else []),'--no-first-run','--no-default-browser-check',
            '--disable-background-networking','--disable-sync','--password-store=basic',
            '--new-window',page.as_uri()]


def operation(root,op):
    source=root/'notes'
    work=root/'copied'
    archive=root/'notes.zip'
    names=[filename(i) for i in range(FILES)]
    if op=='copy':
        shutil.copytree(source,root/'staging')
        (root/'staging').rename(work)
        if sum((work/n).stat().st_size for n in names)!=SIZE*FILES:
            raise ValueError('Incomplete copy')
    elif op=='search':
        matches=[n for n in names if b'scheduler' in (work/n).read_bytes()]
        if matches!=names[::4]:
            raise ValueError('Unexpected search results')
        (root/'index.txt').write_text('\n'.join(matches))
    elif op=='archive':
        with ZipFile(archive,'x',compression=ZIP_DEFLATED,compresslevel=3) as z:
            for n in names:
                z.write(work/n,n)
    elif op=='restore':
        dest=root/'restored'
        dest.mkdir()
        with ZipFile(archive) as z:
            if z.namelist()!=names:
                raise ValueError('Archive contents changed')
            for n in names:
                if z.getinfo(n).file_size!=SIZE:
                    raise ValueError('Unexpected note size')
                (dest/n).write_bytes(z.read(n))
                if (dest/n).read_bytes()!=(source/n).read_bytes():
                    raise ValueError('Restored file mismatch')
    else:
        raise ValueError(op)
    return {'files':FILES,'bytes':FILES*SIZE,'matches':FILES//4 if op=='search' else 0}


def run_files(root,op):
    out=subprocess.run([sys.executable,'-I',str(Path(__file__).resolve()),str(root),op],
                       stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,check=True,timeout=12)
    return json.loads(out.stdout)


if __name__=='__main__':
    if os.geteuid()==0:
        raise SystemExit('Run desktop file tasks as a regular user')
    print(json.dumps(operation(Path(sys.argv[1]),sys.argv[2])))
