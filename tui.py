# SPDX-License-Identifier: GPL-3.0-only
"""Keyboard-driven setup; no curses activity during measurement."""
import curses, subprocess, sys, json, time, os
from idlebench import BASE, SYS, GOV, WORK, EXT_WORK, PROFILE_WORK, PROFILES, read, estimate, VERSION

def menu(stdscr,title,items,pos=0,info=None):
    pos=max(0,min(pos,len(items)-1))
    while True:
        stdscr.erase(); h,w=stdscr.getmaxyx(); room=max(1,h-4-int(bool(info))); top=max(0,pos-room+1)
        def put(y,t,attr=0):
            if y<h-1 and w>2:stdscr.addnstr(y,1,t,w-2,attr)
        put(0,'hC-idlebench v'+VERSION+' | '+title,curses.A_BOLD)
        if info:put(1,info)
        for i in range(top,min(len(items),top+room)):put(i-top+2+int(bool(info)),('> ' if i==pos else '  ')+items[i],curses.A_REVERSE if i==pos else 0)
        put(h-2,'Up/Down | Enter/Space select | Q back');stdscr.refresh();k=stdscr.getch()
        if k in (ord('q'),27):return None
        if k==curses.KEY_UP:pos=(pos-1)%len(items)
        if k==curses.KEY_DOWN:pos=(pos+1)%len(items)
        if k in (10,13,32):return pos

def viewer(stdscr,path):
    lines=read(path).splitlines(); pos=0
    while True:
        stdscr.erase();h,w=stdscr.getmaxyx();n=max(1,h-2)
        for i,l in enumerate(lines[pos:pos+n]):stdscr.addnstr(i,0,l,max(1,w-1))
        stdscr.refresh();k=stdscr.getch()
        if k in (27,ord('q')):return
        if k==curses.KEY_DOWN:pos=min(max(0,len(lines)-n),pos+1)
        if k==curses.KEY_UP:pos=max(0,pos-1)
        if k==curses.KEY_NPAGE:pos=min(max(0,len(lines)-n),pos+n)
        if k==curses.KEY_PPAGE:pos=max(0,pos-n)

def setup(stdscr):
    from napdiag import description
    root=BASE/'results';available=read(SYS/'available_governors').split();cfg=json.loads(read(BASE/'config.json'))
    while True:
        choice=menu(stdscr,'Main menu',['New benchmark','Resume benchmark','View results','System information','Exit'])
        if choice is None or choice==4:return
        if choice in (1,2):
            paths=sorted(root.glob('*/manifest.json'),reverse=True);paths=[p for p in paths if (p.parent/'summary.txt').exists() or choice==1]
            if not paths:menu(stdscr,'No saved runs',['Back']);continue
            i=menu(stdscr,'Select run',[p.parent.name for p in paths]);
            if i is None:continue
            if choice==2:
                folder=paths[i].parent
                from recommend import evaluate
                selected=menu(stdscr,'Scoring method',['Method 4','Method 3 (historical)'])
                if selected is None:continue
                method=(4,3)[selected]
                opts=['View graphical report',f'recommendation-method{method}.txt','summary.txt','summary-full.txt']
                j=menu(stdscr,f'View report · Method {method}',opts)
                if j==0:
                    if os.geteuid()==0:
                        menu(stdscr,'Open report as desktop user (not root)',['Back'])
                    else:
                        try:
                            from report import generate
                            path=generate(folder,folder/f'report-method{method}.html',method)
                            subprocess.Popen(['xdg-open',path.resolve().as_uri()],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
                        except Exception as e:menu(stdscr,'Report error: '+str(e),['Back'])
                elif j is not None:
                    if j==1 and os.geteuid()!=0:
                        try:evaluate(folder,output=folder/opts[j],method=method)
                        except Exception as e:
                            menu(stdscr,'Report error: '+str(e),['Back'])
                            continue
                    if (folder/opts[j]).exists():viewer(stdscr,folder/opts[j])
                    else:menu(stdscr,'Report unavailable',['Back'])
                continue
            return ['--resume','--output',str(paths[i].parent)]
        if choice==3:menu(stdscr,'System information',['Driver: '+read(SYS/'current_driver'),'Current: '+read(GOV),'Available: '+', '.join(available),'Back'],info=description() if 'nap' in available else None);continue
        profile='standard';gs=[g for g in cfg['governors'] if g in available];ws=PROFILE_WORK[profile].copy();runs=3;inhibit=cfg.get('inhibit',True);ref=gs[0] if gs else ''
        j=0
        while True:
            r,i,d,cy,w,re=PROFILES[profile];c=dict(rounds=runs,idle_duration=i,duration=d,cyclic_duration=cy,warmup=w,rest=re)
            labels=['Profile: '+profile,'Governors: '+', '.join(gs),'Workloads: '+str(len(ws)),'Repetitions: '+str(runs),'Reference: '+ref,f'Start ({estimate(c,gs,ws)/60:.1f} min, {len(gs)*len(ws)*runs} measurements)','Inhibition: '+('On' if inhibit else 'Off'),'Back']
            j=menu(stdscr,'New benchmark',labels,j,info=description() if 'nap' in gs else None)
            if j is None or j==7:break
            if j==6:inhibit=not inhibit
            if j==0:
                k=menu(stdscr,'Profile',list(PROFILES));
                if k is not None:profile=list(PROFILES)[k];runs=PROFILES[profile][0];ws=PROFILE_WORK[profile].copy()
            if j in (1,2):
                opts=available if j==1 else WORK+EXT_WORK;selected=gs if j==1 else ws
                k=0
                while True:
                    k=menu(stdscr,'Toggle selection',[('[x] ' if x in selected else '[ ] ')+x for x in opts]+['Done'],k)
                    if k is None or k==len(opts):break
                    x=opts[k];selected.remove(x) if x in selected else selected.append(x)
                if ref not in gs:ref=gs[0] if gs else ''
            if j==3:
                k=menu(stdscr,'Repetitions',[str(x) for x in range(1,21)]);
                if k is not None:runs=k+1
            if j==4 and gs:
                k=menu(stdscr,'Reference',gs);
                if k is not None:ref=gs[k]
            if j==5 and gs and ws:
                if menu(stdscr,'Confirm benchmark',['Start','Cancel'])==0:
                    return ['--profile',profile,'--governors',','.join(gs),'--workloads',','.join(ws),'--runs',str(runs),'--reference',ref,'--output',str(root/time.strftime('%Y%m%d-%H%M%S'))]+([] if inhibit else ['--no-inhibit'])

def launch():
    args=curses.wrapper(setup)
    if args:
        # Replace UI process: no polling or redraw during benchmark.
        import os
        if os.geteuid()==0:
            os.execv(sys.executable,[sys.executable,str(BASE/'idlebench.py'),*args])
        os.execvp('sudo',['sudo','--',sys.executable,str(BASE/'idlebench.py'),*args])
