# SPDX-License-Identifier: GPL-3.0-only
"""Keyboard-driven setup; no curses activity during measurement."""
from dataclasses import dataclass, field
import desktop as focus
import desktop_light as light
import everyday as daily
import multitasking as multi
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
        if k in (ord('q'),ord('Q'),27):return None
        if k==curses.KEY_UP:pos=(pos-1)%len(items)
        if k==curses.KEY_DOWN:pos=(pos+1)%len(items)
        if k in (10,13,32):return pos

def viewer(stdscr,path,content=None):
    import textwrap
    source = read(path).splitlines() if content is None else content
    lines = [line for row in source for line in (textwrap.wrap(row,max(1,stdscr.getmaxyx()[1]-1)) or [''])]
    pos=0
    while True:
        stdscr.erase();h,w=stdscr.getmaxyx();n=max(1,h-2)
        for i,l in enumerate(lines[pos:pos+n]):stdscr.addnstr(i,0,l,max(1,w-1))
        if h>1 and w>1:
            stdscr.addnstr(h-1,0,'Up/Down · PgUp/PgDn · Q back',w-1)
        stdscr.refresh();k=stdscr.getch()
        if k in (27,ord('q'),ord('Q')):return
        if k==curses.KEY_DOWN:pos=min(max(0,len(lines)-n),pos+1)
        if k==curses.KEY_UP:pos=max(0,pos-1)
        if k==curses.KEY_NPAGE:pos=min(max(0,len(lines)-n),pos+n)
        if k==curses.KEY_PPAGE:pos=max(0,pos-n)

def run_choices(root, calibration=False):
    choices = {}
    for path in sorted(root.glob('*/manifest.json'),reverse=True):
        try:
            m = json.loads(read(path))
            if calibration and (m.get('public_export') or m.get('version') != VERSION):
                continue
            cfg = m['config']
            cpu = next((line.partition(':')[2].strip() for line in str(m['cpu']).splitlines()
                        if line.startswith('model name')),str(m['cpu']).partition('\n')[0])
            label = f"{path.parent.name} | {cfg.get('profile','custom')} x{cfg['rounds']} | {m['version']} | {cpu}"
            choices[path.parent] = ' '.join(label.split())
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            continue
    return choices


def select_runs(screen, choices):
    paths = list(choices)
    selected = []
    pos = 0
    while True:
        items = [('[%d] ' % (selected.index(p)+1) if p in selected else '[ ] ') + choices[p]
                 for p in paths]
        items.append(f'Continue ({len(selected)} selected)')
        pos = menu(screen,'A/A · Select oldest first',items,pos,
                   'Choose at least 3 independent runs. Numbers show comparison order.')
        if pos is None:
            return
        if pos == len(paths):
            if len(selected) >= 3:
                return selected
            menu(screen,'Select at least three runs',['Back'])
            continue
        path = paths[pos]
        if path in selected:
            selected.remove(path)
        else:
            selected.append(path)


def open_html(path):
    if os.geteuid() == 0:
        raise PermissionError('Open reports as your desktop user')
    subprocess.Popen(['xdg-open',path.resolve().as_uri()],stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL,start_new_session=True)


def show_analysis(screen, folder):
    data = json.loads(read(folder/'stability.json'))
    from collections import Counter
    lines = [f"{data['mode']} · {data['runs']} run(s) · Method {data['method']}",folder.name,
             'Metric spread',*(f'  {k}: {v}' for k,v in data['counts'].items())]
    if data.get('round_consistency'):
        from repeatability import counts_text
        lines.append('Round consistency')
        for name,p in data['round_consistency'].items():
            lines.extend([name+' · '+counts_text(p['first_counts']),
                          '  Rankings · '+counts_text(p['ranking_counts'])])
            for i,r in enumerate(p['rounds'],1):
                lines.append(f"  R{i}  {r['ranking']}  |  First − second {r['gap']:.2f} pts")
    for name,p in data['profiles'].items():
        label = 'Preliminary options' if p['preliminary'] else 'Recommendations'
        lines.extend([name,'  Ranking ' + ('unchanged' if p['same_order'] else 'changed'),
                      '  '+label+(' unchanged' if p['same_options'] else ' changed')])
    pairs = data.get('pairs',[])
    if pairs:
        lines.append('Pairwise consistency')
        lines.extend(f'  {k}: {v}' for k,v in Counter(r['state'] for r in pairs).items())
    lines.extend(f"Run {i}: {name}" for i,name in enumerate(data.get('sources',[]),1))
    if data.get('desktop_drift'):
        from desktop_drift import summarise
        records=data['desktop_drift']
        lines.append('Desktop timing and order · '+records[0]['mode'])
        from desktop_session import flags
        for change in flags(records):
            lines.append('Review · '+' · '.join(map(str,change)))
        from focus_gc import groups, summary
        for run,work,group in groups(records):
            if any(r.get('gc') for r in group):
                blocks,events,slow,fast,ms,_=summary(group)
                lines.append(f'Run {run} · {work} · GC {group[0]["gc_mode"]} · {events} collections · slow hits {slow} ({ms} ms) · fast hits {fast}')
        trends,positions=summarise(records)
        for run,w,app,n,counts,ties,flag in positions:
            lines.append(f'Run {run} · {w} {app} · leads by position {counts} · ties {ties} · {flag}')
        for run,w,app,g,medians,delta in trends:
            lines.append(f'Run {run} · {w} {app} {g} · {medians} ms · {delta}%')
    if data.get('desktop_pairs'):
        lines.append('Desktop focus pairs · Diagnostic only')
        for r in data['desktop_pairs']:
            lines.append(f"{r['workload']} {r['metric']} {r['left']}/{r['right']} · {r['state']} · "+' '.join(r['outcomes']))
    lines.extend(data['notes'])
    for r in pairs:
        lines.append(f"{r['state']} | {r['workload']} {r['metric']} | {r['left']}/{r['right']} | " +
                     ' '.join(r['outcomes']))
    while True:
        action = menu(screen,folder.name,['Read summary','Open HTML report','Back'],info=lines[0])
        if action == 0:
            viewer(screen,None,lines)
        elif action == 1:
            path = folder/'stability.html'
            open_html(path if path.is_file() else folder/'index.html')
        else:
            return


def stability_menu(screen, root):
    import stability, tempfile
    from pathlib import Path
    reports = BASE/'reports'
    while True:
        action = menu(screen,'Stability analysis',['Within one run','Compare independent runs (A/A)',
                      'Saved analyses','Back'],info='Offline analysis · original runs stay unchanged')
        if action in (None,3):
            return
        try:
            if action == 2:
                saved = sorted(reports.glob('*/stability.json'),reverse=True)
                if not saved:
                    menu(screen,'No saved analyses',['Back'])
                    continue
                i = menu(screen,'Saved analyses',[p.parent.name for p in saved])
                if i is not None:
                    show_analysis(screen,saved[i].parent)
                continue
            if os.geteuid() == 0:
                menu(screen,'Start the TUI without sudo to create reports',['Back'])
                continue
            choices = run_choices(root)
            if len(choices) < (3 if action else 1):
                menu(screen,'Need three runs in results/' if action else 'No runs in results/',['Back'])
                continue
            if action:
                paths = select_runs(screen,choices)
                if not paths:
                    continue
            else:
                i = menu(screen,'Select run',list(choices.values()),info='Spread requires at least three rounds.')
                if i is None:
                    continue
                paths = [list(choices)[i]]
            i = menu(screen,'Generate stability report',['Method 4','Method 3 (historical)','Cancel'])
            if i not in (0,1):
                continue
            screen.erase()
            screen.addnstr(0,0,'Checking measurements and generating report…',max(1,screen.getmaxyx()[1]-1))
            screen.refresh()
            data = stability.analyse(paths,(4,3)[i])
            reports.mkdir(exist_ok=True)
            prefix = time.strftime('%Y%m%d-%H%M%S-') + ('aa-' if action else 'within-')
            folder = Path(tempfile.mkdtemp(prefix=prefix,dir=reports))
            stability.write(data,folder)
            show_analysis(screen,folder)
        except Exception as exc:
            viewer(screen,None,['Analysis error · Q to return',str(exc)])


@dataclass
class DesktopOptions:
    enabled: bool = False
    synthetic: bool = True
    loads: set = field(default_factory=lambda: set(focus.WORK))
    mode: str = 'persistent'
    interval: str = 'fixed'
    gc: str = 'normal'

    def workloads(self, selected):
        if not self.enabled:
            return selected.copy()
        return (selected if self.synthetic else []) + [w for w in focus.WORK if w in self.loads]

    def options(self):
        return ['--focus-mode',self.mode,'--focus-interval',self.interval,'--focus-gc',self.gc]

    def label(self):
        if not self.enabled:
            return 'Off'
        levels = '/'.join(w.split('-')[1] for w in focus.WORK if w in self.loads)
        return f'{levels}% · {self.mode} · {self.interval} · GC {self.gc}'


def desktop_check(screen,cfg,opts,backend=None,browser=None,toolkit=daily.DEFAULT_TOOLKIT,multitask=False):
    if os.geteuid()==0:
        menu(screen,'Run the TUI as your desktop user for this check',['Back'])
        return
    # Restore the normal terminal so live pointer messages remain visible.
    curses.def_prog_mode()
    curses.endwin()
    try:
        args=[sys.executable,str(BASE/'idlebench.py')]
        args+=['--check-desktop-light','--input-backend',backend] if backend else ['--check-desktop',*opts.options()]
        if browser:
            args=[sys.executable,str(BASE/'idlebench.py'),'--check-desktop-multitasking' if multitask else '--check-desktop-everyday','--input-backend',backend,'--everyday-browser',browser,'--everyday-toolkit',toolkit]
        display=cfg.get('wayland_display','auto')
        if display and display!='auto':
            args.extend(['--wayland-display',display])
        try:
            subprocess.run(args,check=True)
        except (OSError,subprocess.CalledProcessError) as exc:
            print('Desktop check failed ·',exc)
        input('Press Enter to return to the menu ')
    except (EOFError,KeyboardInterrupt):
        pass
    finally:
        curses.reset_prog_mode()
        screen.clear()
        screen.refresh()


def desktop_menu(screen,cfg,opts,workloads,gs,settings,append_work=()):
    pos=0
    selectors={
        5:('Focus mode','mode',('persistent','legacy'),['Persistent','Legacy']),
        6:('Switch interval','interval',tuple(focus.INTERVALS),
           ['Fixed · 250 ms','Jitter · 200–300 ms','Short · 125 ms','Long · 500 ms']),
        7:('Python cyclic GC','gc',focus.GC_MODES,
           ['Trace collections','Disable automatic GC while sampling','Normal · no tracing'])
    }
    while True:
        chosen=opts.workloads(workloads)+list(append_work)
        seconds=estimate(dict(settings,focus_interval=opts.interval),gs,chosen)
        labels=['Enable desktop tests     '+('Yes' if opts.enabled else 'No'),
                'Include synthetic tests  '+('No · desktop only' if opts.enabled and not opts.synthetic else 'Yes')]
        for w,title in zip(focus.WORK,('Idle          0%','Medium load  50%','Full load   100%')):
            labels.append(('[x] ' if w in opts.loads else '[ ] ')+title)
        for title,key,values,choices in selectors.values():
            labels.append(f'{title:<25}'+choices[values.index(getattr(opts,key))])
        labels.extend(['Run desktop check','Back'])
        info=f'{seconds/60:.1f} min · {len(gs)*len(chosen)*settings["rounds"]} measurements · Check uses 8 unloaded pairs'
        pos=menu(screen,'Desktop responsiveness',labels,pos,info)
        if pos is None or pos==9:
            return
        if pos==0:
            opts.enabled=not opts.enabled
        elif pos==1:
            opts.synthetic=not opts.synthetic if opts.enabled else False
            opts.enabled=True
        elif 2<=pos<=4:
            load=focus.WORK[pos-2]
            if opts.loads=={load}:
                menu(screen,'Keep one load selected or disable desktop tests',['Back'])
                continue
            opts.loads.symmetric_difference_update({load})
            opts.enabled=True
        elif pos in selectors:
            title,key,values,choices=selectors[pos]
            index=menu(screen,title,choices,values.index(getattr(opts,key)))
            if index is not None:
                setattr(opts,key,values[index])
        elif pos==8:
            desktop_check(screen,cfg,opts)


def setup(stdscr):
    from napdiag import description
    import guided
    root=BASE/'results';available=read(SYS/'available_governors').split() if (SYS/'available_governors').is_file() and GOV.is_file() else [];cfg=json.loads(read(BASE/'config.json'))
    while True:
        choice=menu(stdscr,'Main menu',['Guided benchmark · Start here','Advanced benchmark','Resume benchmark',
                      'View results','Stability analysis','Desktop check','System information','About CPU idle governors','Exit'])
        if choice is None or choice==8:return
        if choice==0:
            args=guided.wizard(stdscr,root,SYS,GOV,cfg)
            if args:return args
            continue
        if choice==7:
            viewer(stdscr,None,guided.ABOUT)
            continue
        if choice==5:
            desktop_check(stdscr,cfg,DesktopOptions())
            continue
        if choice==4:
            stability_menu(stdscr,root)
            continue
        if not available and choice!=3:
            menu(stdscr,'CPUIdle unavailable · offline reports only',['Back'])
            continue
        if choice in (2,3):
            paths=sorted(root.glob('*/manifest.json'),reverse=True);paths=[p for p in paths if (p.parent/'summary.txt').exists() or choice==2]
            if not paths:menu(stdscr,'No saved runs',['Back']);continue
            i=menu(stdscr,'Select run',[p.parent.name for p in paths]);
            if i is None:continue
            if choice==3:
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
                            open_html(path)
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
        if choice==6:menu(stdscr,'System information',['Driver: '+read(SYS/'current_driver'),'Current: '+read(GOV),'Available: '+', '.join(available),'Back'],info=description() if 'nap' in available else None);continue
        desktop=DesktopOptions()
        light_mode=0
        light_modes=['Off','Light only','Append Light','Everyday only','Append Everyday','Light + Everyday only','Append Light + Everyday',
                     'Multitasking only','Append Multitasking','Everyday + Multitasking only',
                     'Append Everyday + Multitasking','All three only','Append all three']
        session_choices=[[],[light.WORK],[light.WORK],[daily.WORK],[daily.WORK],light.WORKS[:2],light.WORKS[:2],
                         [multi.WORK],[multi.WORK],light.BROWSER_WORKS,light.BROWSER_WORKS,light.WORKS,light.WORKS]
        browsers=('auto',*daily.BROWSERS)
        browser='auto'
        toolkit=daily.DEFAULT_TOOLKIT
        backend='auto'
        source=None
        profile='standard';gs=[g for g in cfg['governors'] if g in available];ws=PROFILE_WORK[profile].copy();runs=3;inhibit=cfg.get('inhibit',True);ref=gs[0] if gs else ''
        j=0
        while True:
            r,i,d,cy,w,re=PROFILES[profile];c=dict(rounds=runs,idle_duration=i,duration=d,cyclic_duration=cy,warmup=w,rest=re)
            c['focus_interval']=desktop.interval
            exclusive=light_mode in (1,3,5,7,9,11)
            chosen=[] if exclusive else desktop.workloads(ws)
            if light_mode:
                chosen.extend(session_choices[light_mode])
            synthetic_label=str(len(ws)) if not desktop.enabled or desktop.synthetic else 'Off · desktop only'
            if exclusive:
                synthetic_label='Off · '+light_modes[light_mode]
            labels = ['Profile: '+profile, 'Governors: '+', '.join(gs), 'Synthetic workloads: '+synthetic_label,
                      'Repetitions: '+str(runs), 'Reference: '+ref, 'Inhibition: '+('On' if inhibit else 'Off'),
                      'Calibration: '+(source.name if source else 'Automatic'),
                      'Desktop responsiveness: '+('Off · '+light_modes[light_mode] if exclusive else desktop.label()),
                      'Desktop sessions: '+light_modes[light_mode]+(' · '+backend if light_mode else ''),
                      f'Start ({estimate(c,gs,chosen)/60:.1f} min, {len(gs)*len(chosen)*runs} measurements)', 'Back']
            j=menu(stdscr,'Advanced benchmark',labels,j,info=description() if 'nap' in gs else None)
            if j is None or j==10:break
            if j==8:
                pos=0
                while True:
                    pos=menu(stdscr,'Desktop sessions · experimental',
                             ['Workloads: '+light_modes[light_mode],'Input backend: '+backend,
                              'Run Desktop Light check','Browser: '+browser,'Run Desktop Everyday check','Browser toolkit: '+toolkit,'Run Desktop Multitasking check','Back'],pos,
                             'Moves the mouse and scrolls. Save your work and leave the desktop untouched.')
                    if pos is None or pos==7:
                        break
                    if pos==0:
                        k=menu(stdscr,'Desktop sessions',light_modes,light_mode)
                        if k is not None:
                            light_mode=k
                    elif pos==1:
                        k=menu(stdscr,'Input backend',list(light.BACKENDS),light.BACKENDS.index(backend))
                        if k is not None:
                            backend=light.BACKENDS[k]
                    elif pos==2:
                        desktop_check(stdscr,cfg,None,backend)
                    elif pos==3:
                        k=menu(stdscr,'Everyday browser',list(browsers),browsers.index(browser))
                        if k is not None:
                            browser=browsers[k]
                    elif pos in (4,6):
                        desktop_check(stdscr,cfg,None,backend,browser,toolkit,pos==6)
                    elif pos==5:
                        k=menu(stdscr,'Browser toolkit',list(daily.TOOLKITS),daily.TOOLKITS.index(toolkit))
                        if k is not None:
                            toolkit=daily.TOOLKITS[k]
                continue
            if j in (2,7) and exclusive:
                menu(stdscr,'Choose an Append mode to combine tests',['Back'])
                continue
            if j==7:
                desktop_menu(stdscr,cfg,desktop,ws,gs,c,session_choices[light_mode])
            if j==2 and desktop.enabled and not desktop.synthetic:
                if menu(stdscr,'Synthetic tests are off',['Enable and edit','Back'])!=0:
                    continue
                desktop.synthetic=True
            if j==6:
                choices=run_choices(root, calibration=True)
                k=menu(stdscr,'Calibration',['Automatic',*choices.values()],info='Same runner version only. Settings are checked at launch.')
                if k is not None:
                    source=list(choices)[k-1] if k else None
            if j==5:inhibit=not inhibit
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
            if j==9:
                if not gs or not chosen:
                    menu(stdscr,'Select a governor and at least one workload',['Back'])
                    continue
                args=['--profile',profile,'--governors',','.join(gs),'--workloads',','.join(chosen),
                      '--runs',str(runs),'--reference',ref,'--output',str(root/time.strftime('%Y%m%d-%H%M%S'))]
                if light_mode:
                    args+=['--input-backend',backend]
                    if set(light.BROWSER_WORKS).intersection(chosen):
                        args+=['--everyday-browser',browser,'--everyday-toolkit',toolkit]
                    if not desktop.enabled or exclusive:
                        try:
                            args+=['--wayland-display',focus.resolve_display(cfg.get('wayland_display','auto'))]
                        except ValueError as exc:
                            viewer(stdscr,None,['Desktop unavailable · Q to return',str(exc)])
                            continue
                if desktop.enabled and not exclusive:
                    try:
                        display=focus.check(cfg.get('wayland_display','auto'),desktop.mode)
                    except Exception as exc:
                        viewer(stdscr,None,['Desktop unavailable · Q to return',str(exc)])
                        continue
                    args+=desktop.options()+['--wayland-display',display]
                if not inhibit:
                    args.append('--no-inhibit')
                if source:
                    args+=['--calibration-from',str(source)]
                title='Confirm benchmark' if not light_mode else 'Desktop tests will move the mouse and scroll'
                if menu(stdscr,title,['Start','Cancel'])==0:
                    return args

def launch():
    args=curses.wrapper(setup)
    if args:
        # Replace UI process: no polling or redraw during benchmark.
        import os
        if os.geteuid()==0:
            os.execv(sys.executable,[sys.executable,str(BASE/'idlebench.py'),*args])
        os.execvp('sudo',['sudo','--',sys.executable,str(BASE/'idlebench.py'),*args])
