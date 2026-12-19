# SPDX-License-Identifier: GPL-3.0-only
"""Read-only setup for the standard CPUIdle comparison. No measurement loop."""
import curses
import os
from pathlib import Path
import shutil
import textwrap
import time

from idlebench import PROFILES, PROFILE_WORK, estimate, read, system_supply

PRIORITIES=('Balanced','Responsive','Efficiency','All')
LABELS=('Everyday balance','Faster responses','Lower energy use','Compare all priorities')
PROFILES_ORDER=('quick','standard','extended')
ABOUT=[
    'A CPU idle governor chooses how deeply a CPU sleeps while it waits for work. Deeper sleep can save energy and take longer to leave.',
    '',
    'MENU uses previous idle periods and upcoming timers to estimate how long a CPU can sleep.',
    'TEO uses timers and patterns in earlier wakeups to choose a sleep state.',
    'NAP is optional. It balances energy use and wakeup delay. Its behaviour depends on the kernel and power profile.',
    '',
    'Guided benchmark compares available MENU, TEO and NAP governors plus your active governor. Use Advanced benchmark to select other governors such as LADDER.',
    'Quick gives a first impression. Standard repeats the tests three times. For real window switching on Plasma Wayland, use Advanced benchmark.',
    '',
    'The benchmark temporarily switches governors and restores the original setting on normal exit. It never edits your boot configuration.',
]


def power_source(root=Path('/sys/class/power_supply')):
    battery=False
    discharging=False
    try:
        for d in root.iterdir():
            if not system_supply(d):
                continue
            if read(d/'type')=='Battery':
                battery=True
                discharging |= (d/'status').is_file() and read(d/'status')=='Discharging'
            elif (d/'online').is_file() and read(d/'online')=='1':
                return 'External power'
    except OSError:
        return 'Unknown'
    if discharging:
        return 'Battery · keep the power source unchanged'
    return 'Unknown' if battery else 'No system battery detected'


def processor():
    try:
        for line in read(Path('/proc/cpuinfo')).splitlines():
            key,_,value=line.partition(':')
            if key.strip()=='model name' and value.strip():
                return value.strip()
    except OSError:
        pass
    return 'CPU model unavailable'


def plan(profile,gs):
    rounds,idle,duration,cyclic,warmup,rest=PROFILES[profile]
    settings=dict(rounds=rounds,idle_duration=idle,duration=duration,
                  cyclic_duration=cyclic,warmup=warmup,rest=rest)
    works=PROFILE_WORK[profile]
    minutes=round(estimate(settings,gs,works)/60)
    hours,remainder=divmod(minutes,60)
    elapsed=f'{hours} h {remainder:02d} min' if hours else f'{minutes} min'
    return rounds,rounds*len(gs)*len(works),elapsed


def page(screen,title,lines,actions,pos=0):
    """Keep all actions visible. Scroll the description on small terminals."""
    offset=0
    while True:
        screen.erase()
        h,w=screen.getmaxyx()
        if h<9+len(actions) or w<42:
            if w>1:
                screen.addnstr(0,0,'Enlarge terminal or Q to go back',w-1)
            if screen.getch() in (27,ord('q'),ord('Q')):
                return None
            continue
        def put(i,s,style=0):
            screen.addnstr(i,1,s,w-2,style)
        put(0,title,curses.A_BOLD)
        content=[part for line in lines for part in textwrap.wrap(line,w-3) or ['']]
        height=h-len(actions)-5
        limit=max(0,len(content)-height)
        offset=min(offset,limit)
        for i,line in enumerate(content[offset:offset+height]):
            put(i+2,line)
        start=min(h-2-len(actions),len(content)+4)
        for i,item in enumerate(actions):
            put(start+i,('> ' if pos==i else '  ')+item,
                curses.A_REVERSE if pos==i else 0)
        put(h-1,'PgUp/PgDn scroll · Enter select · Q back' if limit else 'Up/Down · Enter select · Q back')
        screen.refresh()
        key=screen.getch()
        if key in (ord('q'),ord('Q'),27):
            return None
        if key==curses.KEY_UP:
            pos=(pos-1)%len(actions)
        if key==curses.KEY_DOWN:
            pos=(pos+1)%len(actions)
        if key==curses.KEY_NPAGE:
            offset=min(limit,offset+height)
        if key==curses.KEY_PPAGE:
            offset=max(0,offset-height)
        if key in (10,13,32,curses.KEY_ENTER):
            if offset<limit and actions[pos]=='Start benchmark':
                offset=min(limit,offset+height)
            else:
                return pos


def wizard(screen,root,sysdir,gov,cfg):
    priority,profile,step=0,1,0
    while True:
        try:
            available=list(dict.fromkeys(read(sysdir/'available_governors').split()))
            current=read(gov)
            gs=[g for g in available if g in ('menu','teo','nap',current)]
        except OSError:
            gs,current=[],''
        if len(gs)<2 or current not in gs:
            if current not in gs:
                message='Cannot verify the active governor against the available list. Check System information.'
            elif len(available)>1:
                message=('Guided comparison needs at least two governors. Only '+current.upper()+
                         ' qualifies. Use Advanced benchmark to add '+', '.join(g.upper() for g in available if g not in gs)+'.')
            else:
                message='A comparison needs at least two available governors. Use Advanced benchmark for a single baseline.'
            page(screen,'Guided benchmark',[message],['Back'])
            return None
        if step==0:
            choice=page(screen,'1 / 3 · What matters most?',[
                'A governor chooses how deeply the CPU sleeps between tasks.',
                'Every option runs the same tests. Your choice highlights a priority in the HTML report.',
                '',
                'Everyday balance weighs energy and response times together.',
                'Choose Faster responses to prioritise wakeup and request delays.',
                'Choose Lower energy use to prioritise CPU energy savings.',
                "If unsure, compare all priorities."],LABELS,priority)
            if choice is None:
                return None
            priority=choice
            step=1
        elif step==1:
            labels=[]
            for name in PROFILES_ORDER:
                rounds,_,elapsed=plan(name,gs)
                labels.append(f'{name.title():9} {rounds} round{"s" if rounds>1 else " "} · ~{elapsed}')
            choice=page(screen,'2 / 3 · How long can you test?',[
                f"Comparing {', '.join(g.upper() for g in gs)}.",
                *(['Other options in Advanced benchmark · '+', '.join(g.upper() for g in available if g not in gs)]
                  if len(gs)<len(available) else []),
                'Quick gives a first impression. One round cannot establish a reliable lead.',
                'Standard is recommended for a first decision.',
                'Extended checks whether close results hold up over five rounds.',
                '',
                'Estimates exclude setup, calibration and retries.'],labels,profile)
            if choice is None:
                step=0
                continue
            profile=choice
            step=2
        else:
            name=PROFILES_ORDER[profile]
            rounds,count,elapsed=plan(name,gs)
            tools=['turbostat','cyclictest','schbench']
            if os.geteuid()!=0:
                tools.append('sudo')
            missing=[x for x in tools if not shutil.which(x)]
            lines=['Processor     '+processor(),'Power         '+power_source(),
                   'Current       '+current.upper(),
                   'Compare       '+', '.join(g.upper() for g in gs),
                   'Priority      '+LABELS[priority],
                   f'Test          {name.title()} · {rounds} round{"s" if rounds!=1 else ""} · {count} measurements',
                   'Estimate      ~'+elapsed+' plus setup',
                   'Sleep block   '+('Requested' if cfg.get('inhibit',True) else 'Disabled in config.json'),
                   'Tools         '+('Missing '+', '.join(missing) if missing else 'Required commands found'),
                   '', 'Close other applications and leave the system unused.',
                   'The original governor is restored on normal exit. No boot settings change.',
                   'Results are saved in a new timestamped folder under results/.']
            if missing:
                lines.append('Install the missing tools and recheck before starting.')
            actions=['Recheck tools' if missing else 'Start benchmark','Change duration','Change priority','Cancel']
            choice=page(screen,'3 / 3 · Review your benchmark',lines,actions)
            if choice is None or choice==1:
                step=1
            elif choice==2:
                step=0
            elif choice==3:
                return None
            elif not missing:
                return ['--profile',name,'--governors',','.join(gs),'--reference',current,
                        '--report-priority',PRIORITIES[priority],
                        '--output',str(root/time.strftime('%Y%m%d-%H%M%S'))]
