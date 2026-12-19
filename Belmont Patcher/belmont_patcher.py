#!/usr/bin/env python3
"""
Belmont's Curse patcher (unofficial fan mod)
--------------------------------------------
by PromptedNotProud (made with AI assistance)

One installer for everything: patches GameAssembly.dll and two settings files and fixes the
resolution names in the settings menu. Everything is rebuilt
from clean copies of your own game files kept in ./stock, so it can always be undone.

Easiest: double-click Install.bat (opens a window with all options).
Command line (from this folder):
    python belmont_patcher.py                    install with the saved settings
    python belmont_patcher.py --gui              open the settings window
    python belmont_patcher.py --set=camera_zoom_factor=1.15    override one option for this run
    python belmont_patcher.py --no-bundles       skip the menu text (no extra packages)
    python belmont_patcher.py --uninstall        restore every original file

Options chosen in the window are saved to belmont_settings.json; CONFIG below holds the defaults.
After a Steam update just run it again: it sees the new vanilla files, saves them as the new
stock copies and patches those.
"""
PATCHER_AUTHOR = 'PromptedNotProud'
PATCHER_VERSION = 'v0.30.1'   # semantic versioning MAJOR.MINOR.PATCH: features -> MINOR, fixes only -> PATCH; v20..v27 = 0.20.0..0.27.0
CONFIG = {
    # resolution and anti-aliasing
    'resolutions':        True,   # the resolution list: 16:9 from 1280x720 to 7680x4320 plus 2560x1080, 3440x1440 and 5120x1440;
                                  #   every menu entry is the size you get (an entry appears only if your monitor offers it)
    'ultrawide':          False,  # EXPERIMENTAL: the ultra-wide entries render at their own width (21:9, 32:9) instead of the
                                  #   16:9 image with black bars the game normally gives; needs 'resolutions'
    'taa_menu':           True,   # the Anti-Aliasing menu offers TAA (Unity's temporal AA, shipped with the game but hidden)
    'smaa_high':          True,   # SMAA quality High instead of Low
    'reflection_aa':      'smaa', # anti-aliasing on water and mirror reflections: 'off', 'smaa' or 'taa' (post-processing on the
                                  #   reflection camera: its brightness is clamped to the main image's range, so reflected
                                  #   lights may look dimmer)
    # image quality
    'shadow_quality':     True,   # soft shadows on, higher realtime shadow resolution
    'reflection_shadows': True,   # water and mirror reflections render shadows (costs GPU time)
    'lightshaft_quality': True,   # light shafts at 32 samples, full resolution
    'anisotropic_16x':    True,   # force anisotropic filtering on every texture
    # camera
    'camera_zoom':        True,   # pulls the follow camera in
    'camera_zoom_factor': 1.25,   #   1.25 = characters 25% larger on screen
    'camera_zoom_boss_factor': 1.0, #   zoom used while a boss fight's dynamic camera is active (1.0 = stock framing;
                                    #   boss arenas are framed to fit the screen, extra zoom there makes the camera chase)
    'camera_zoom_full_below': 13.5, #   areas the game frames up to this many world units high get the full closer camera...
    'camera_zoom_stock_above': 14.0, #  ...areas framed this high or more get the stock framing (blended in between); most
                                     #  areas are 12-13.5 units high, the deliberately wide ones 14-18
    'camera_zoom_stock_on_zoom_out': True, # cameras the level switches to on purpose (door openings, vistas, set
                                     #  pieces) that frame wider than the room's follow camera get the stock framing
    'camera_toggle':      True,   # a key in game switches between the closer camera and the stock framing (to see more of
                                  #   the room when needed; the zoom eases over as usual). A system sound confirms each switch.
    'camera_toggle_key':  'F8',   #   F1..F12, or a Windows virtual-key code
    # motion
    'smooth_motion':      True,   # every object the simulation moves or rotates (water wheels, platforms, gates, cutscene
                                  #   props, projectiles) is drawn between its last two positions, animated props get the
                                  #   game's own animation smoothing, cutscene camera blends and cutscene walking update every
                                  #   rendered frame; in both tick-rate modes
    'sim_rate':           1,      # tick rate: 1 = 30 Hz (stock). 4 = 120 Hz and 2 = 60 Hz are EXPERIMENTAL: every object still
                                  #   runs the stock 30 Hz code once per frame; the player's frames start on the tick a button is
                                  #   pressed or the stick moves (lower input latency, identical movement). See AUDIT_NOTES.md.
    'sched_hold':         1,      #   sched: frames after an early start before the gained ticks are paid back one per
                                  #   frame (1 = the frame in which the new action begins is never stretched)
    'sched_move':         True,   #   sched: a change of stick/d-pad direction also starts the player's frame early
    'sched_smooth':       True,   #   sched: keep the player's drawn position continuous when a frame starts early
    'low_latency':        False,  # EXPERIMENTAL: Unity's queued frames 2 -> 1 (QualitySettings.maxQueuedFrames, any GPU):
                                  #   measured 1.6 ms less on average (up to ~3 ms once frames queue up); may cost a little frame rate when the GPU is maxed out
    # gameplay
    'skip_splash':        True,   # boot straight to the title screen: no company logos or startup notices
    'dialogue_preload':   True,   # loads dialogue portraits in the background when a cutscene starts (no hitch on the first line)
    'font_preload':       True,   # removes hitching in the game from font loading (Unity's list of the installed Windows fonts
                                  #   is built while the first room loads instead of during gameplay)
}
REFLECTION_AA_CHOICES = ('off', 'smaa', 'taa')

# ============================================================================
#  Signature engine
# ============================================================================
# Signature engine shared by generator and patcher (pure stdlib)
import struct
class PE:
    def __init__(s, b):
        s.b=b
        pe=struct.unpack_from('<I',b,0x3c)[0]; s.pe=pe
        s.nsec=struct.unpack_from('<H',b,pe+6)[0]
        s.optsz=struct.unpack_from('<H',b,pe+20)[0]
        s.opt=pe+24
        s.base=struct.unpack_from('<Q',b,s.opt+24)[0]
        s.secalign,s.filealign=struct.unpack_from('<II',b,s.opt+32)
        s.sizeofimage=struct.unpack_from('<I',b,s.opt+56)[0]
        s.sizeofheaders=struct.unpack_from('<I',b,s.opt+60)[0]
        s.shoff=s.opt+s.optsz
        s.secs=[]
        for i in range(s.nsec):
            o=s.shoff+40*i
            name=b[o:o+8].rstrip(b'\0').decode()
            vs,va,rs,rp=struct.unpack_from('<IIII',b,o+8); ch=struct.unpack_from('<I',b,o+36)[0]
            s.secs.append(dict(name=name,vs=vs,va=va,rs=rs,rp=rp,ch=ch,hdr=o))
    def v2o(s,va):
        r=va-s.base
        for x in s.secs:
            if x['va']<=r<x['va']+max(x['vs'],x['rs']) and r-x['va']<x['rs']: return x['rp']+r-x['va']
        raise ValueError(hex(va))
    def o2v(s,o):
        for x in s.secs:
            if x['rp']<=o<x['rp']+x['rs']: return s.base+x['va']+o-x['rp']
        return None
    def code_ranges(s):
        return [(x['rp'],x['rp']+min(x['rs'],x['vs'])) for x in s.secs if x['ch']&0x20000000 and not x['name'].startswith('.mod')]
    def exports(s):
        dd=s.opt+112; rva,size=struct.unpack_from('<II',s.b,dd)
        o=s.v2o(s.base+rva); b=s.b
        nfun,nnames,afun,anames,aord=struct.unpack_from('<IIIII',b,o+20)
        funcs=[struct.unpack_from('<I',b,s.v2o(s.base+afun)+4*i)[0] for i in range(nfun)]
        res={}
        no=s.v2o(s.base+anames); oo=s.v2o(s.base+aord)
        for i in range(nnames):
            nr=struct.unpack_from('<I',b,no+4*i)[0]; ordi=struct.unpack_from('<H',b,oo+2*i)[0]
            p=s.v2o(s.base+nr); e=b.index(b'\0',p)
            res[b[p:e].decode()]=s.base+funcs[ordi]
        return res
    def imports(s):
        dd=s.opt+112+8; rva,size=struct.unpack_from('<II',s.b,dd)
        res={}
        if not rva: return res
        o=s.v2o(s.base+rva); b=s.b
        while True:
            ilt,ts,fc,nm,iat=struct.unpack_from('<IIIII',b,o)
            if not nm: break
            t=ilt or iat; i=0
            while True:
                e=struct.unpack_from('<Q',b,s.v2o(s.base+t)+8*i)[0]
                if not e: break
                if not e>>63:
                    p=s.v2o(s.base+(e&0x7fffffff)+2); q=b.index(b'\0',p)
                    res.setdefault(b[p:q].decode(),s.base+iat+8*i)
                i+=1
            o+=20
        return res
    def cstr(s,va,maxlen=200):
        try: o=s.v2o(va)
        except ValueError: return None
        e=s.b.find(b'\0',o,o+maxlen)
        if e<0: return None
        t=s.b[o:e]
        if len(t)<6 or any(c<32 or c>126 for c in t): return None
        return t.decode()

def match_at(pe,o,sig):
    b=pe.b; pat=sig['pat']
    if o<0 or o+len(pat)>len(b): return False
    for i,v in enumerate(pat):
        if v is not None and b[o+i]!=v: return False
    for rel,ln,s in sig.get('str',[]):
        disp=struct.unpack_from('<i',b,o+rel)[0]
        va=pe.o2v(o+rel)
        if va is None or pe.cstr(va+4+ln+disp)!=s: return False
    return True

def find(pe,sig,limit=3):
    pat=sig['pat']
    # longest literal run
    best=(0,0); i=0
    while i<len(pat):
        if pat[i] is None: i+=1; continue
        j=i
        while j<len(pat) and pat[j] is not None: j+=1
        if j-i>best[1]-best[0]: best=(i,j)
        i=j
    lit=bytes(pat[best[0]:best[1]])
    out=[]
    for a,z in pe.code_ranges():
        p=pe.b.find(lit,a,z)
        while p>=0:
            o=p-best[0]
            if match_at(pe,o,sig):
                out.append(o)
                if len(out)>=limit: return out
            p=pe.b.find(lit,p+1,z)
    return out

def sig_to_json(sig): return {'pat':''.join('??' if v is None else '%02x'%v for v in sig['pat']),'str':sig.get('str',[]),'off':sig.get('off',0)}
def sig_from_json(j):
    p=j['pat']; return {'pat':[None if p[i:i+2]=='??' else int(p[i:i+2],16) for i in range(0,len(p),2)],'str':[tuple(x) for x in j.get('str',[])],'off':j.get('off',0)}

SPEC_B64 = (
    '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'
    'R/mPJ5IhF5COHWRvgbGH9YmQfX6Pm+XMtj0/iNexDR5ky/PTxJGJF4gmPW4nEDSx5zRWV0lcMsYa8feWeHgwfAo1i8btRoB5iZZc'
    'gbHILyBCInfNcN4iJACxXMRcVcW+OPIk4mbTWIlnK4I9vgd/R42Z5uqoX4Isj0mRLCB5pUgSstkoRn0pehPwiYCRzcd0NxXux+Y9'
    'VNx6hshknZHcvoPKKGeSZpjUUTTHSZLfQ/HNNUsZ88i5fddM3LbvaBtY9nw9X8/X8/V8PV/P1/P1fD1fz9fz9Xw9X8/X8/V8PV/P'
    '1/P1fD1fz9fz9Xw9X8/X8/V8PV/P1/P1fD1fz9fz9Xw9X8/X8/V8PV/P1/P1fD1fz9fz9Xw9X8/X8/V8PV/P1/P1fH2Z6+V3L176'
    'dRsuwtXL719wyayFkra+rVOJxeMHoKg7/9unjzdQ8tNPwsD9ybu90/3D1bu9s5d/+e7FTxqbnRyfnpWFjqeKe0dnfSHnDkrf7u4M'
    'JZWGkrPV6d7Zu+NU5EwsOnlH98IquN/Z+UPfSAoc1enhUMKFqKAIXnd88Me9VKT0rKhSsyIrZ0Vu1lAyMy0yRhAsP6zevNtLZU6z'
    'VHa092McPFe56G0aqzCcT4sswXi2f7g3lDmGeH3z+qwvkkxOW0pBKP396mDv3UkskQrbIdp3Xr/ef3N0fBRHJ5Ww05dI3UPRF1V8'
    'CgSeYTCrZWeEk5VTU5RI49zyaKzGyq+PD3f2j4ZubYXVd04PV8cne0epzFapbP9w521q7jgW7h7snJ7C244PV0c7h/mRcP0j6Hh1'
    '9qeT/EQSa8E9PTh+9du93fRiZ/jG/og4i/05saE/xRnyVUE8PH8ZSv58fDxMEiWlm5VF9th98+eiSCZgD09Wb45SmUNq7kIJvOHs'
    '3c7R6Zvjd4fxmaXZQO+GeZnKLHZ79nboVjOJI9oVRZFk03mkFc0jgA2767GCB7NQzTcHfWs8CXLCshVz2OHpm72hljXVlE0q6/is'
    'zLFZPfyWwIQ5DavMrIgm9agoCoiT3Z2TfiBGaDdnQTwtZMqCRlgzY0E8nmMDy1imsf7p6fAyywhqLDr93X6cqpZHQXb6+6GaIgAP'
    'j4oS46jk3VBkCPev98v+jcll746HUqvkJi6x1sgplwAZ+rI8ra0jBtjHSmerg+PjNHhH45pUJWpPq+KXdqm4xL4TcsosTnM1Fmau'
    'IsG7v7MDTQet4ao4JCp+NRRbUkVQjIqnKCahUr6JMxHlx2ssevP25PgdIGe/f6hc8fDVH169OtjLj/Tw6NX4kSSEvIZ3D3qJKYFk'
    '+fHNbp64UESAH7z6HVY7+sPBQS6v7FTJMOWw7smPB0NzrWaqjukoiN7Gt0DZy4u6CReos//x8sN6/dfVx+twc34J99hfLFnf3MYi'
    '0ip9rXB1C2WVyGXvfQ33pBNvbj81q08fr8/ff8A6XMhceO7riwvsSqi+6BZ6W918vCZTosrFdQ09tFAmuMhlN5epiCwQ4NWz4yNs'
    'xSqaICcrIGlf0r/g7+s1jl4x1Xd+HTocRQVkQrvlur4Mq5bAYaoHoIVxIURRW1PRz52n3hXJXirq1le3sSJSTNEwTv90uNo9JAWw'
    'f/TmmJ5pYvn4DIa5egu8cbh3thNHy+L4UcL/jjDGlB1KXsUiovvu6s/vds72YglpZehz//AoFuhYsH/0x1xQ9TXepF5IGq1QwcZ7'
    'QpT/sALzLbQrIOv1L4QJEhT44OaXm1UE0URjoy8E1oBSyyxLpR99/RHr8So3Pr+NRXi8fCq6RKsRJE7V31+vqaQfSnt+E9twXZTE'
    'WoYoBCDt/nCcgDQRyNeHO/83FliWq/xwfPA6lalcdvjHVGJzyelhLKHpcX5L/B0ZwglBZcCORaGtRoVxKjjLcymAvIqzgcR0Lmqw'
    'qCLeuW1vV7cfPl39lTiMx5GcvU4MDTxvE0ODMDr84cdYKEVfeHCQy6qh4slOLFNsKNs92X+dSiMCdncOf7f3p1iU2e6Hg+NUkLju'
    'hx/2YwGPr/zz6cnebiqpUkluk+ben09zm2Hq+e7vOPM0qcVYclFffqTCRFssvH0fS1Q/0bygEmv7OhcX/xnnmItgHBz8Pg1Z/fOf'
    'UHIVQhvl2M3len374fzqPXoivXYvDNPSWhgr9lKhjxT5ggKf23oLNl7WfAeo+rIhnG+SAiuN7UL/zMzh0o4uJHvvBBW+TuEIjf2w'
    'iQc28b3GTtdLD2Lxus7y86fB/hws1rGGKVusQvs+kDPY26ilbVrYmIVtuWSDTGyPl6CLVn5N4uinUlnTgybUl/MH/gMItr5NNjIL'
    'y6u0uApLq7QER4bJxHgpjMin46278DAxqAh0gpIATFZhYQ2WVuDY+hszXMFTpXUUbweVNeLd0uiaG1svUT+ilLxY13F0yUiZcM7F'
    '+ufVRX0brvwvVCvZKJNa7Xl9sX7/KYw67C2pwYCa2E2EzkEdLxl0cztuwXz75z//Hz5Gwus='
)

# ============================================================================
#  Patcher logic
# ============================================================================
import os, sys, json, zlib, base64, shutil, hashlib, struct, re

def log(*a): print(*a); sys.stdout.flush()

PATCH_HOOKS = []   # extra blob settings of the diagnostics build (patcher_diag.py); empty in the release

def load_spec(): return json.loads(zlib.decompress(base64.b64decode(SPEC_B64)))

def has_mod_sections(b):
    pe=PE(b); return any(s['name'] in ('.modt','.modd') for s in pe.secs)

def add_sections(b, code, datalen, writable=False):
    pe=PE(b); b=bytearray(b)
    last=max(pe.secs,key=lambda s:s['va'])
    va=(last['va']+max(last['vs'],last['rs'])+pe.secalign-1)//pe.secalign*pe.secalign
    hdr_end=pe.shoff+40*pe.nsec
    first_raw=min(s['rp'] for s in pe.secs if s['rp'])
    assert hdr_end+80<=first_raw, "no room for section headers"
    assert all(v==0 for v in b[hdr_end:hdr_end+80]), "header slack not empty"
    fa=pe.filealign
    raw=(len(b)+fa-1)//fa*fa
    b+=b'\0'*(raw-len(b))
    csize=(len(code)+fa-1)//fa*fa
    tva=va; dva=va+((csize+pe.secalign-1)//pe.secalign*pe.secalign)
    dsize=(datalen+fa-1)//fa*fa
    def sh(name,vs,v,rs,rp,ch): return name.ljust(8,b'\0')+struct.pack('<IIIIIIHHI',vs,v,rs,rp,0,0,0,0,ch)
    b[hdr_end:hdr_end+40]=sh(b'.modt',len(code),tva,csize,raw,0xE0000020 if writable else 0x60000020)
    b[hdr_end+40:hdr_end+80]=sh(b'.modd',datalen,dva,dsize,raw+csize,0xC0000040)
    struct.pack_into('<H',b,pe.pe+6,pe.nsec+2)
    soi=(dva+datalen+pe.secalign-1)//pe.secalign*pe.secalign
    struct.pack_into('<I',b,pe.opt+56,soi)
    b+=code+b'\0'*(csize-len(code))+b'\0'*dsize
    return b, pe.base+tva, pe.base+dva

def patch_dll(stock, cfg, spec):
    pe=PE(stock)
    report={}
    # 1. locate all patch sites
    sites=[]
    for p in spec['patches']:
        sg=sig_from_json(p['sig']); m=find(pe,sg,limit=2)
        ok=False; va=None
        if len(m)==1:
            va=pe.o2v(m[0])+sg['off']; o=pe.v2o(va)
            if p['type'] in ('bytes','jmp_to'):
                # 'wild': byte positions allowed to differ (rip-relative displacements to metadata, which move in every build)
                old=bytes.fromhex(p['old']); cur=stock[o:o+len(old)]; wild=set(p.get('wild',()))
                ok = len(cur)==len(old) and all(cur[i]==old[i] for i in range(len(old)) if i not in wild)
            elif p['type'] in ('call_to','call_sym'):
                ok = stock[o]==int(p['op'],16)
            elif p['type']=='rip_to':
                ok = stock[o:o+p['disp_at']]==bytes.fromhex(p['old_prefix'])
        sites.append((p,va if ok else None))
    # 2. symbols
    exp=pe.exports(); imp=pe.imports(); syms={}
    for k,s in spec['symbols'].items():
        if s['type']=='export': syms[k]=exp.get(s['name'])
        elif s['type']=='import': syms[k]=imp.get(s['name'])
        elif s['type']=='rip':
            m=find(pe,sig_from_json(s['sig']),limit=2)
            if len(m)==1:
                va=pe.o2v(m[0])+s['sig'].get('off',0); o=pe.v2o(va)
                syms[k]=va+s['insn_len']+struct.unpack_from('<i',stock,o+s['disp_at'])[0]
            else: syms[k]=None
        else:
            m=find(pe,sig_from_json(s['sig']),limit=2); syms[k]=pe.o2v(m[0])+s['sig'].get('off',0) if len(m)==1 else None
    bad=set()
    for idx,(p,va) in enumerate(sites):
        if va is None: continue
        if p['type']=='call_to':
            o=pe.v2o(va); t=va+5+struct.unpack_from('<i',stock,o+1)[0]
            if syms.get(p['capture']) is None: syms[p['capture']]=t
            elif syms[p['capture']]!=t: bad.add(idx)
        if p['type']=='jmp_to' and p.get('ret_sym'): syms[p['ret_sym']]=va+p['ret_off']
        for dn,(doff,dexp) in p.get('defs',{}).items():
            do=pe.v2o(va+doff)
            if stock[do:do+len(bytes.fromhex(dexp))]==bytes.fromhex(dexp): syms[dn]=va+doff
            else: bad.add(idx)
        if p['type']=='call_sym':
            o=pe.v2o(va); t=va+5+struct.unpack_from('<i',stock,o+1)[0]
            if syms.get(p['expect']) not in (None,t): bad.add(idx)
    sites=[(p,None if i in bad else va) for i,(p,va) in enumerate(sites)]
    # 3. decide features
    feats={}
    for p,va in sites: feats.setdefault(p['feature'],[]).append(va is not None)
    enabled={}
    N=int(cfg.get('sim_rate',1) or 1)
    sm=bool(cfg.get('smooth_motion',True))
    raa=str(cfg.get('reflection_aa','smaa')).lower()
    wants={'sim_core':N>1,'sim_sched':N>1,'sched_core':N>1,'sim_beam':N>1,
           'smoothing':sm,'cutscene_camera':sm,'cutscene_goto':sm,
           'reflection_aa_smaa':raa=='smaa','reflection_aa_taa':raa=='taa',
           'ultrawide':bool(cfg.get('ultrawide',False)) and bool(cfg.get('resolutions',True)),
           'camera_zoom_edges':bool(cfg.get('camera_zoom',True))}
    found={}
    for f,oks in feats.items():
        want=wants.get(f,cfg.get(f,False))
        found[f]=all(oks) and all(syms.get(n) for n in spec['needs'].get(f,[]))
        enabled[f]=bool(want and found[f])
    # the scheduler needs its core hooks; a faster tick needs the scheduler, otherwise stay at 30 Hz
    if enabled.get('sim_sched') and not enabled.get('sched_core'): enabled['sim_sched']=False
    if not enabled.get('sim_sched'): enabled['sim_core']=False; enabled['sched_core']=False
    # v0.30.1: without the faster tick itself the scheduler has nothing to do, so none of its hooks goes in and the game
    # runs the plain 30 Hz build (0.30.0 left them in, idle, when the game update of 2026-12-14 broke one sim_core site).
    # sim_beam is a reader of fixedDeltaTime that only newer builds of the game have: with sim_core or not at all.
    if not enabled.get('sim_core'): enabled['sim_sched']=False; enabled['sched_core']=False; enabled['sim_beam']=False
    if not enabled.get('resolutions'): enabled['ultrawide']=False
    if not enabled.get('camera_zoom'): enabled['camera_zoom_edges']=False
    for f in feats:
        want=wants.get(f,cfg.get(f,False))
        if not found[f]: report[f]='NOT FOUND (skipped)' if want else 'off (not found in this build)'
        elif enabled[f]: report[f]='ON'
        else: report[f]='off (needs another part that was not found)' if want else 'off'
    if N>1 and not enabled.get('sim_core'): N=1; report['sim_rate_effective']='30 Hz (faster rate unavailable in this build)'
    for f in ('reflection_aa_smaa','reflection_aa_taa'): report.pop(f,None)
    if report.get('sim_beam')!='ON': report.pop('sim_beam',None)     # optional: not every build of the game has it
    report['reflection_aa']='off' if raa not in ('smaa','taa') else ('ON (%s)'%raa.upper() if enabled.get('reflection_aa_'+raa) else 'NOT FOUND (skipped)')
    # 4. build blob
    bl=spec['blob']; code=bytearray(bytes.fromhex(bl['code']))
    cvk=key_vk(cfg)
    cam_on=bool(cvk) and enabled.get('camera_zoom') and 'P_CAMKEY' in bl['labels'] \
        and all(syms.get(n) for n in ('IAT_GMHW','IAT_LLW','IAT_GPA','IAT_GCPID'))
    if cvk: report['camera_toggle']=('ON (%s: closer <-> stock camera in game)'%cfg.get('camera_toggle_key','F8')) if cam_on \
        else ('off (needs the closer camera)' if not enabled.get('camera_zoom') else 'NOT AVAILABLE')
    out,tva,dva=add_sections(stock,bytes(code),bl['datalen'])
    pe2=PE(bytes(out))
    def label_va(l): return tva+bl['labels'][l]
    co=pe2.v2o(tva)
    for off,name in bl['fixups']:
        t=syms.get(name)
        if t is None: t=tva+off+4   # unresolved: points to itself, never executed
        struct.pack_into('<i',out,co+off,t-(tva+off+4))
    zoom=float(cfg.get('camera_zoom_factor',1.25))
    struct.pack_into('<f',out,co+bl['labels']['P_ZOOMK'],1.0/zoom)
    if 'P_ZHLO' in bl['labels']:
        lo=float(cfg.get('camera_zoom_full_below',13.5)); hi=float(cfg.get('camera_zoom_stock_above',14.0))
        if hi<=lo: hi=lo+0.01
        struct.pack_into('<ff',out,co+bl['labels']['P_ZHLO'],lo,hi)
    if 'P_ZSPEC' in bl['labels']:
        zs=bool(cfg.get('camera_zoom_stock_on_zoom_out',True)) and all(syms.get(n) for n in ('OBJ_GETNAME','RESOLVE'))
        struct.pack_into('<I',out,co+bl['labels']['P_ZSPEC'],1 if zs else 0)
    if 'P_ZOOMKB' in bl['labels']:
        zb=float(cfg.get('camera_zoom_boss_factor',1.0) or 1.0)
        struct.pack_into('<f',out,co+bl['labels']['P_ZOOMKB'],1.0/zb)
    struct.pack_into('<i',out,co+bl['labels']['P_SIMN'],N)
    struct.pack_into('<f',out,co+bl['labels']['P_INVN'],1.0/N)
    if 'P_SIMNF' in bl['labels']: struct.pack_into('<f',out,co+bl['labels']['P_SIMNF'],float(N))
    for lab in [l for l in bl['labels'] if l.startswith('P_SYM_')]:
        t=syms.get(lab[6:])
        if t: struct.pack_into('<i',out,co+bl['labels'][lab],t-tva)
    for lab in [l for l in bl['labels'] if l.startswith('P_IAT_')]:
        t=syms.get('IAT_'+lab[6:])
        if t: struct.pack_into('<i',out,co+bl['labels'][lab],t-tva)
    if 'P_GTON' in bl['labels']: struct.pack_into('<I',out,co+bl['labels']['P_GTON'],1 if sm else 0)
    if 'P_IAAON' in bl['labels']: struct.pack_into('<I',out,co+bl['labels']['P_IAAON'],1 if sm else 0)
    if 'P_TDTON' in bl['labels']: struct.pack_into('<I',out,co+bl['labels']['P_TDTON'],1 if enabled.get('sim_sched') else 0)
    if 'P_CAMKEY' in bl['labels']: struct.pack_into('<I',out,co+bl['labels']['P_CAMKEY'],cvk if cam_on else 0)
    if 'P_LLQ' in bl['labels']: struct.pack_into('<I',out,co+bl['labels']['P_LLQ'],1 if enabled.get('low_latency') else 0)
    if 'P_SCHON' in bl['labels']:
        struct.pack_into('<I',out,co+bl['labels']['P_SCHON'],1 if enabled.get('sim_sched') and N>1 else 0)
        # the player may lead the world grid by less than one frame, so every world frame sees exactly one player frame
        struct.pack_into('<I',out,co+bl['labels']['P_DMAX'],max(0,N-1))
        struct.pack_into('<I',out,co+bl['labels']['P_SCHHOLD'],max(0,min(8,int(cfg.get('sched_hold',1) or 0))))
        struct.pack_into('<I',out,co+bl['labels']['P_SCHMV'],1 if cfg.get('sched_move',True) else 0)
        struct.pack_into('<I',out,co+bl['labels']['P_SCHSM'],1 if cfg.get('sched_smooth',True) else 0)
    for fn in PATCH_HOOKS: fn(out, co, bl, cfg, enabled, syms, report, tva, pe2)
    # 5. apply site patches
    for p,va in sites:
        if va is None or not enabled.get(p['feature']): continue
        o=pe2.v2o(va); t=p['type']
        if t=='bytes':
            new=bytes.fromhex(p['new']); out[o:o+len(new)]=new
        elif t=='jmp_to':
            n=len(bytes.fromhex(p['old'])); j=b'\xe9'+struct.pack('<i',label_va(p['label'])-(va+5))
            out[o:o+n]=j+b'\x90'*(n-5)
        elif t=='call_to':
            struct.pack_into('<i',out,o+1,label_va(p['label'])-(va+5))
        elif t=='call_sym':
            struct.pack_into('<i',out,o+1,syms[p['sym']]-(va+5))
        elif t=='rip_to':
            if p.get('new_prefix'): np_=bytes.fromhex(p['new_prefix']); out[o:o+len(np_)]=np_
            struct.pack_into('<i',out,o+p['disp_at'],label_va(p['label'])-(va+p['insn_len']))
    disp={'sim_core':'tick_rate_fast','sim_sched':'tick_rate_scheduler','sched_core':'scheduler_hooks','sim_beam':'tick_rate_beam_effects'}
    return bytes(out), {disp.get(k,k):v for k,v in report.items()}

# ---------------- asset patches (globalgamemanagers / .assets) ----------------
def patch_assets(data_dir, stock_dir, cfg):
    rep={}
    # URP pipeline asset (High tier)
    src=os.path.join(stock_dir,'globalgamemanagers.assets')
    b=bytearray(open(src,'rb').read())
    name=b'RedWine_URP_Settings_High'
    i=b.find(struct.pack('<i',len(name))+name)
    want=cfg.get('shadow_quality',False)
    ok=False
    if i>0:
        o=i-28
        EXP={228:256,244:1024,248:128,252:256,256:512,324:2}
        if all(struct.unpack_from('<i',b,o+k)[0]==v for k,v in EXP.items()) and b[o+312]==0:
            ok=True
            if want:
                for k,v in {228:2048,244:4096,248:512,252:1024,256:2048,324:3}.items(): struct.pack_into('<i',b,o+k,v)
                b[o+312]=1
    rep['shadow_quality']=('ON' if want else 'off') if ok else ('NOT FOUND (skipped)' if want else 'off (not found)')
    _atomic_write(os.path.join(data_dir,'globalgamemanagers.assets'),bytes(b))
    # QualitySettings: force anisotropic filtering on High tier
    src=os.path.join(stock_dir,'globalgamemanagers')
    b=bytearray(open(src,'rb').read())
    want=cfg.get('anisotropic_16x',False); ok=False
    i=b.find(b'\x04\x00\x00\x00High')
    while i>0 and not ok:
        base=i+8
        pl,sh,sr,sp,sc=struct.unpack_from('<5i',b,base)
        if sh in (0,1,2) and 1<=sc<=4 and struct.unpack_from('<i',b,base+56)[0]==0 and struct.unpack_from('<i',b,base+60)[0] in (0,1,2):
            ok=True
            if want: struct.pack_into('<i',b,base+60,2)
        i=b.find(b'\x04\x00\x00\x00High',i+1)
    rep['anisotropic_16x']=('ON' if want else 'off') if ok else ('NOT FOUND (skipped)' if want else 'off (not found)')
    _atomic_write(os.path.join(data_dir,'globalgamemanagers'),bytes(b))
    # v19: the reflection renderer (UniversalRendererData 'ReflectionRenderer') has no PostProcessData, so URP cannot run
    # SMAA on reflection cameras; give it the main renderer's. Both objects: name, 2 debug shader PPtrs, feature list,
    # feature map, native-pass flag, then postProcessData and xrSystemData (PPtr = int file id + long path id).
    src=os.path.join(stock_dir,'globalgamemanagers.assets')
    b=bytearray(open(os.path.join(data_dir,'globalgamemanagers.assets'),'rb').read())
    want=str(cfg.get('reflection_aa','smaa')).lower() in ('smaa','taa'); ok=False
    i=b.find(b'\x12\x00\x00\x00ReflectionRenderer'); j=b.find(b'\x0c\x00\x00\x00MainRenderer')
    def _after_lists(base,nlen):
        p=base+32+((nlen+3)&~3)+24
        n=struct.unpack_from('<i',b,p)[0]; p+=4+12*n
        n=struct.unpack_from('<i',b,p)[0]; p+=4+8*n
        return p+4
    if i>0 and j>0:
        pr=_after_lists(i-28,18); pm=_after_lists(j-28,12)
        fid,pid=struct.unpack_from('<iq',b,pm)
        if fid==0 and 0<pid<(1<<40) and struct.unpack_from('<iq',b,pr)==(0,0) and struct.unpack_from('<iq',b,pr+12)==struct.unpack_from('<iq',b,pm+12):
            ok=True
            if want: struct.pack_into('<iq',b,pr,0,pid)
    rep['reflection_post_data']=('ON' if want else 'off') if ok else ('NOT FOUND (skipped)' if want else 'off (not found)')
    _atomic_write(os.path.join(data_dir,'globalgamemanagers.assets'),bytes(b))
    return rep

SETTINGS_FILE = 'belmont_settings.json'

def here_dir(): return os.path.dirname(os.path.abspath(__file__))

def is_game_dir(d):
    try: return os.path.exists(os.path.join(d, 'GameAssembly.dll')) and any(f.endswith('_Data') and os.path.isdir(os.path.join(d, f)) for f in os.listdir(d))
    except OSError: return False

def find_game(arg=None):
    for d in ([arg] if arg else []) + [os.path.dirname(here_dir()), here_dir(), os.getcwd()]:
        if d and is_game_dir(d): return os.path.abspath(d)
    return None

def parse_value(v):
    """--set=key=value: True/False, numbers, or a plain string"""
    if v.lower() in ('true', 'false'): return v.lower() == 'true'
    try: return float(v) if '.' in v else int(v)
    except ValueError: return v

def load_cfg():
    cfg = dict(CONFIG)
    p = os.path.join(here_dir(), SETTINGS_FILE)
    if os.path.exists(p):
        try:
            saved = json.load(open(p))
            if 'smooth_motion' not in saved:          # v23: one switch per mode; v22 and older: five switches
                if 'smooth_30' in saved or 'smooth_120' in saved:
                    saved['smooth_motion'] = bool(saved.get('smooth_30', True)) or bool(saved.get('smooth_120', True))
                elif 'smoothing' in saved:
                    saved['smooth_motion'] = bool(saved.get('smoothing', True)) and bool(saved.get('smooth_objects', True))
            # v0.28: TAA is a 4th menu entry instead of replacing "None"; reflection AA is a choice instead of a switch
            if 'taa_menu' not in saved and 'taa_replaces_none' in saved: saved['taa_menu'] = bool(saved['taa_replaces_none'])
            if isinstance(saved.get('reflection_aa'), bool): saved['reflection_aa'] = 'smaa' if saved['reflection_aa'] else 'off'
            cfg.update({k: v for k, v in saved.items() if k in CONFIG})
        except Exception: pass
    if str(cfg.get('reflection_aa', 'smaa')).lower() not in REFLECTION_AA_CHOICES: cfg['reflection_aa'] = 'smaa'
    return cfg

VK_NAMES = dict(('F%d' % i, 0x6f + i) for i in range(1, 13))
def key_vk(cfg):
    """virtual-key code of the camera key, 0 when it is off"""
    if not cfg.get('camera_toggle', False): return 0
    k = cfg.get('camera_toggle_key', 'F8')
    if isinstance(k, str): return VK_NAMES.get(k.strip().upper(), 0)
    try: return int(k) if 0 < int(k) < 0xff else 0
    except (TypeError, ValueError): return 0

def save_cfg(cfg):
    _atomic_write(os.path.join(here_dir(), SETTINGS_FILE), json.dumps({k: cfg[k] for k in CONFIG if k in cfg}, indent=1).encode())

def _data_dir(game): return os.path.join(game, [f for f in os.listdir(game) if f.endswith('_Data') and os.path.isdir(os.path.join(game, f))][0])

def _atomic_write(path, data):
    """Write next to the target, then swap it in: an interrupted install (window closed, crash, power cut) leaves the
    previous file in place instead of a truncated one. Retries the swap for a few seconds (antivirus scan, Steam)."""
    import time
    tmp = path + '.belmont_tmp'
    with open(tmp, 'wb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    for i in range(20):
        try:
            os.replace(tmp, path); return
        except PermissionError:
            if i < 19: time.sleep(0.5)
    try: os.remove(tmp)
    except OSError: pass
    raise PermissionError("%s could not be replaced (the game or another program has it open). Close the game and "
                          "click Apply again; the previous file is unchanged." % os.path.basename(path))

def _atomic_copy(src, dst):
    _atomic_write(dst, open(src, 'rb').read())
    try: shutil.copystat(src, dst)
    except OSError: pass

def _refresh_stock(game, log):
    stock_dir = os.path.join(here_dir(), 'stock'); os.makedirs(stock_dir, exist_ok=True)
    dll = os.path.join(game, 'GameAssembly.dll'); data_dir = _data_dir(game)
    cur = open(dll, 'rb').read()
    try: modded = has_mod_sections(cur) if cur[:2] == b'MZ' else None
    except Exception: modded = None
    if modded is None:
        log("GameAssembly.dll is damaged (%d bytes, probably an interrupted install); it is rebuilt from the stock copy." % len(cur))
    elif not modded:
        sp = os.path.join(stock_dir, 'GameAssembly.dll')
        if not os.path.exists(sp) or hashlib.sha256(open(sp, 'rb').read()).hexdigest() != hashlib.sha256(cur).hexdigest():
            log("Vanilla GameAssembly.dll found, saving it as the stock copy.")
            _atomic_copy(dll, sp)
            for f in ('globalgamemanagers', 'globalgamemanagers.assets'): _atomic_copy(os.path.join(data_dir, f), os.path.join(stock_dir, f))
    for f in ('GameAssembly.dll', 'globalgamemanagers', 'globalgamemanagers.assets'):
        if not os.path.exists(os.path.join(stock_dir, f)):
            raise RuntimeError("Missing stock copy of %s. Verify the game files in Steam (Properties > Installed Files > Verify) and run again." % f)
    return stock_dir, dll, data_dir

def install(game, cfg, log, bundles=True):
    stock_dir, dll, data_dir = _refresh_stock(game, log)
    spec = load_spec()
    stock = open(os.path.join(stock_dir, 'GameAssembly.dll'), 'rb').read()
    if hashlib.sha256(stock).hexdigest() != spec['stock_sha256']:
        log("Note: this is a different game build than the patcher was made for. Searching by signature...")
    log("Belmont Patcher %s, game folder: %s" % (PATCHER_VERSION, game))
    # The resolution menu is two halves: the sizes live in GameAssembly.dll, their names in the asset bundles (one table
    # per language). They must change together, or the menu shows the wrong names for what it applies (v0.29.2: a player
    # whose package install failed saw "1920x1080" as the highest entry of a 1440p monitor). So the bundles go first, and
    # the DLL's resolution patch is applied only while the names are in place.
    rep = {}
    if bundles:
        log("Updating asset bundles (menu text)...")
        try: patch_bundles(game, here_dir(), cfg, log, rep)
        except Exception as e:
            log("Asset bundle step failed: %r. Continuing with the rest of the mod." % (e,)); rep['menu_text'] = rep['taa_menu'] = 'FAILED'
    want_res = bool(cfg.get('resolutions', True)); lst = labels_state(game, here_dir())
    dcfg = dict(cfg)
    if want_res and lst != 'on': dcfg['resolutions'] = False
    log("Patching GameAssembly.dll...")
    out, drep = patch_dll(stock, dcfg, spec)
    rep.update(drep)
    if want_res and lst != 'on':
        why = 'the menu text could not be updated' if bundles else 'the asset bundle step was skipped'
        if lst == 'mixed': why = 'only part of the menu text is updated'
        rep['resolutions'] = 'off (%s, see above; fix that and click Apply again)' % why
        if cfg.get('ultrawide'): rep['ultrawide'] = 'off (needs Improved Resolutions)'
    rep.update(patch_assets(data_dir, stock_dir, cfg))
    _atomic_write(dll, out)
    log("GameAssembly.dll written (sha256 %s)" % hashlib.sha256(out).hexdigest()[:16])
    w = max(len(k) for k in rep)
    log("")
    for k in sorted(rep): log("  %-*s  %s" % (w, k, rep[k]))
    if want_res and lst != 'on':
        log("\nImproved Resolutions stays off until the menu text is updated: the new sizes and their names in the menu"
            "\nmust change together. The rest of the mod is installed.")
    n = int(cfg.get('sim_rate', 1) or 1)
    if n > 1 and rep.get('tick_rate_fast') != 'ON': n = 1
    how = '' if n == 1 else ' (scheduler: stock 30 Hz frames, input on the next tick; experimental)'
    log("\nDone. Tick rate: %d Hz%s." % (30 * n, how))
    if n == 1 and int(cfg.get('sim_rate', 1) or 1) > 1:
        log("The %d Hz input rate you chose is not available for this version of the game: a game update changed the code"
            "\nit needs. The game runs at its normal 30 Hz input rate until the patcher is updated." % (30 * int(cfg.get('sim_rate', 1) or 1)))
    if rep.get('camera_toggle', '').startswith('ON'):
        log("In game, %s switches between the closer camera and the stock framing." % cfg.get('camera_toggle_key', 'F8'))
    if rep.get('ultrawide') == 'ON':
        log("Ultra-wide rendering is on: 2560x1080, 3440x1440 and 5120x1440 render at their own width when your monitor offers them.")
    return rep

def uninstall(game, log):
    stock_dir, dll, data_dir = _refresh_stock(game, log)
    _atomic_copy(os.path.join(stock_dir, 'GameAssembly.dll'), dll)
    for f in ('globalgamemanagers', 'globalgamemanagers.assets'): _atomic_copy(os.path.join(stock_dir, f), os.path.join(data_dir, f))
    log("Restored the original GameAssembly.dll and game settings files.")
    try: restore_bundles(game, here_dir(), log)
    except Exception as e: log("Asset bundle restore failed: %r" % (e,))
    log("Uninstall complete. The game is back to stock.")

def main():
    args = sys.argv[1:]
    if '--gui' in args or not args and os.path.basename(sys.executable).lower().startswith('pythonw'):
        import traceback
        errp = os.path.join(here_dir(), 'belmont_error.log')
        try:
            import tkinter
        except Exception:
            msg = ("This Python (%s, %s) has no tkinter, so the settings window can't open.\n"
                   "Reinstall Python from python.org and keep 'tcl/tk and IDLE' ticked, or use the command line:\n"
                   "  python belmont_patcher.py\n" % (sys.version.split()[0], sys.executable))
            open(errp, 'w').write(msg + traceback.format_exc()); print(msg); sys.exit(2)
        try:
            return run_gui()
        except Exception:
            tb = traceback.format_exc()
            open(errp, 'w').write("Python %s at %s\n%s" % (sys.version, sys.executable, tb))
            print(tb); print("Saved to " + errp); sys.exit(3)
    game_arg = next((a for a in args if not a.startswith('-')), None)
    game = find_game(game_arg)
    if not game:
        print("Game folder not found. Put the 'Belmont Patcher' folder inside the game folder, or pass the game folder as an argument."); sys.exit(1)
    cfg = load_cfg()
    for a in args:
        if a.startswith('--set='):
            k, v = a[6:].split('=', 1)
            if k not in CONFIG: print("Unknown option %r (see CONFIG at the top of this file)." % k); sys.exit(1)
            cfg[k] = parse_value(v)
    if '--uninstall' in args: uninstall(game, log)
    else: install(game, cfg, log, bundles='--no-bundles' not in args)

# ============================================================================
#  Asset bundles: resolution menu names
#  (needs UnityPy, installed on first use)
#  v20: the texture mipmaps of v15-v19 are gone. Bundles an older version rewrote for mipmaps are put back to
#  their stock copies on the next Install, and the Addressables catalog is rewritten from the stock one.
# ============================================================================
BUNDLE_PKGS = [('UnityPy', 'UnityPy>=1.25,<1.26')]
RES_STOCK = [(800,600),(1280,720),(1024,768),(1280,1024),(1650,1050),(1920,1080),(2560,1080),(1920,1200),
             (2560,1440),(3440,1440),(5120,1440),(3840,2160)]
# must match RES_LIST used for the GameAssembly.dll resolution patch (gen_spec.py): menu entry k gets label RES_NEW[k]
RES_NEW   = [(1280,720),(1366,768),(1600,900),(1920,1080),(2560,1080),(2560,1440),(3440,1440),(3840,2160),
             (5120,1440),(5120,2880),(5760,3240),(7680,4320)]
BUNDLE_VER = 7   # stored per bundle in bundle_state.json; a bundle written by another version is redone from its stock copy

def _sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''): h.update(blk)
    return h.hexdigest()

def ensure_packages(log):
    import importlib, importlib.util, subprocess, site
    def missing(): return [pip for mod, pip in BUNDLE_PKGS if importlib.util.find_spec(mod) is None]
    m = missing()
    if not m: return True
    log("Installing the Python package needed for the menu text (one time, needs internet):")
    log("  " + ", ".join(m))
    kw = {}
    if os.name == 'nt': kw['creationflags'] = 0x08000000   # no console window
    def run(args):
        try:
            p = subprocess.Popen([sys.executable, '-m'] + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors='replace', **kw)
        except OSError as e:
            log("  " + str(e)); return 1
        for line in p.stdout:
            line = line.rstrip()
            if line and not line.startswith('  Downloading') and 'already satisfied' not in line: log("  " + line)
        return p.wait()
    if run(['pip', '--version']) != 0: run(['ensurepip', '--upgrade'])
    if run(['pip', 'install', '--disable-pip-version-check'] + m) != 0:
        run(['pip', 'install', '--user', '--disable-pip-version-check'] + m)
    try:
        us = site.getusersitepackages()
        if us not in sys.path and os.path.isdir(us): sys.path.append(us)
    except Exception: pass
    importlib.invalidate_caches()
    m = missing()
    if m: log("Could not install: " + ", ".join(m) + ". The menu text was skipped."); return False
    log("Packages installed.")
    return True

_LABEL = re.compile(r'^(\d{3,4})(\D{1,3})(\d{3,4})$')
# English text the shipped game leaves empty, so Unity falls back to French ("Aucun" in the Anti-Aliasing option).
# (string table entry id, text); applied only to the English settings table and only while the entry is empty.
EN_FIXES = [(412388007, 'None')]
def _relabel(env):
    n = 0
    for o in env.objects:
        if o.type.name != 'MonoBehaviour': continue
        try: raw = o.get_raw_data()
        except Exception: continue
        if b'3440' not in raw or b'5120' not in raw: continue
        try: t = o.read_typetree()
        except Exception: continue
        td = t.get('m_TableData') if isinstance(t, dict) else None
        if not isinstance(td, list): continue
        hit = nfix = 0
        loc = t.get('m_LocaleId') if isinstance(t.get('m_LocaleId'), dict) else {}
        if loc.get('m_Code') == 'en':
            fix = dict(EN_FIXES)
            for ent in td:
                if ent.get('m_Id') in fix and not (ent.get('m_Localized') or '').strip():
                    ent['m_Localized'] = fix[ent['m_Id']]; nfix += 1
        for ent in td:
            mm = _LABEL.match(ent.get('m_Localized') or '')
            if not mm: continue
            k = (int(mm.group(1)), int(mm.group(3)))
            if k in RES_STOCK:
                w, h = RES_NEW[RES_STOCK.index(k)]
                ent['m_Localized'] = '%d%s%d' % (w, mm.group(2), h); hit += 1
        if hit >= 10: o.save_typetree(t); n += hit + nfix   # only the table that holds the resolution names
    return n

def _replace(tmp, dst, log):
    """os.replace with retries: on Windows the rename of a freshly written file is sometimes refused for a moment
    (antivirus scan, Steam, the game itself still open)"""
    import time
    for i in range(20):
        try: os.replace(tmp, dst); return True
        except PermissionError: time.sleep(0.5)
    try: os.remove(tmp)
    except OSError: pass
    log("  %s: could not be written (file in use? close the game), skipped for now" % os.path.basename(dst)[:12])
    return False

def _save_state(st, path):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f: json.dump(st, f)
    os.replace(tmp, path)

def _copy_back(src, dst, log):
    """put a stock copy back over the game's file (via a temporary file, so a locked file is reported, not half-written)"""
    tmp = dst + '.tmp'
    shutil.copy2(src, tmp)
    return _replace(tmp, dst, log)

def _bundle_paths(game, here):
    data_dir = [os.path.join(game, d) for d in os.listdir(game) if d.endswith('_Data') and os.path.isdir(os.path.join(game, d))][0]
    aa = os.path.join(data_dir, 'StreamingAssets', 'aa')
    st = os.path.join(here, 'stock')
    return dict(bdir=os.path.join(aa, 'StandaloneWindows64'), cat=os.path.join(aa, 'catalog.json'),
                sdir=os.path.join(st, 'bundles'), scat=os.path.join(st, 'catalog.json'), stp=os.path.join(st, 'bundle_state.json'),
                old=os.path.join(st, 'mip_state.json'))

def labels_state(game, here):
    """are the game's menu files carrying this version's resolution names right now? 'on' (every language table
    rewritten by this version and unchanged since), 'off' (none), 'mixed' (some): read from bundle_state.json and the
    files themselves, so a failed or skipped bundle step, a game update or an older version's edit all count as not on"""
    P = _bundle_paths(game, here)
    try: st = json.load(open(P['stp']))
    except Exception: return 'off'
    on = total = 0
    for f in st.get('labels', []):
        md = (st.get('mod') or {}).get(f)
        if isinstance(md, dict) and not md.get('lbl'): continue    # a table without resolution names (nothing to relabel)
        total += 1
        tag = str(st.get('applied', {}).get(f, '')); gp = os.path.join(P['bdir'], f)
        if tag.split(':')[0] == str(BUNDLE_VER) and 'lbl' in tag.split(':')[-1].split(',') \
                and os.path.exists(gp) and st.get('out', {}).get(f) == _sha(gp): on += 1
    return 'off' if not on else ('on' if on == total else 'mixed')

def restore_bundles(game, here, log):
    P = _bundle_paths(game, here)
    n = 0
    if os.path.isdir(P['sdir']):
        for f in os.listdir(P['sdir']):
            if f.endswith('.bundle'): shutil.copy2(os.path.join(P['sdir'], f), os.path.join(P['bdir'], f)); n += 1
    if os.path.exists(P['scat']): shutil.copy2(P['scat'], P['cat'])
    if os.path.exists(P['stp']):
        st = json.load(open(P['stp'])); st['applied'] = {}; st['out'] = {}; st['mod'] = {}; st.pop('cat_out', None)
        _save_state(st, P['stp'])
    log("Restored %d asset bundles and the Addressables catalog." % n)

def _scan_bundles(names, src_of, need, log):
    """one pass over every bundle: the ones holding the resolution menu table (one per language, 'labels') and the one
    holding the Video settings definition ('video')"""
    import UnityPy, gc
    log("Scanning %d asset bundles for the menu text (one time, a few minutes)..." % len(names))
    labels, video = [], []
    for i, f in enumerate(names):
        try:
            env = UnityPy.load(src_of(f))
            for o in env.objects:
                if o.type.name == 'MonoBehaviour':
                    raw = o.get_raw_data()
                    if 'labels' in need and b'3440' in raw and b'1440' in raw and b'5120' in raw and b'Settings_Video' not in raw:
                        labels.append(f)
                    if 'video' in need and b'video/antialiasing' in raw and _AA_OPTS[0] in raw: video.append(f)
            del env
        except Exception: pass
        if i % 200 == 199: log("  %d/%d" % (i + 1, len(names))); gc.collect()
    gc.collect()
    return sorted(set(labels)), sorted(set(video))

# Video settings: the Anti-Aliasing EnumSetting's options, each serialized as id string, LocalizedString name (table
# reference string, entry key id int64, key string, fallback state, wait flag, variable count), int value, float data,
# bool supported.
_AA_OPTS = [b'\x08\x00\x00\x00disabled', b'\x04\x00\x00\x00fxaa', b'\x04\x00\x00\x00smaa', b'\x03\x00\x00\x00taa\x00']
def _aa_options(raw):
    """[(id, keyid_offset, keyid, value, supported_offset, supported)] for the 4 options, or None if the layout is not the expected one"""
    k = raw.find(b'video/antialiasing')
    p = raw.find(_AA_OPTS[0], k) if k >= 0 else -1
    if p < 4 or struct.unpack_from('<i', raw, p - 4)[0] != 4: return None
    out = []
    def sstr(q):
        n = struct.unpack_from('<i', raw, q)[0]
        if not 0 <= n < 256: raise ValueError
        return raw[q + 4:q + 4 + n], q + 4 + ((n + 3) & ~3)
    try:
        for want_id, val in zip((b'disabled', b'fxaa', b'smaa', b'taa'), range(4)):
            sid, q = sstr(p)
            if sid != want_id: return None
            ref, q = sstr(q)
            if not ref.startswith(b'GUID:'): return None
            kpos = q; keyid = struct.unpack_from('<q', raw, q)[0]; q += 8
            key, q = sstr(q)
            fb, wait, nvars = struct.unpack_from('<3i', raw, q)   # fallback state, wait-for-completion, local variables count
            if not (0 <= fb < 8 and wait in (0, 1) and nvars == 0): return None
            q += 12
            value, data = struct.unpack_from('<if', raw, q); q += 8
            sup = raw[q]
            if value != val or sup not in (0, 1): return None
            out.append((sid.decode(), kpos, keyid, value, q, sup)); p = q + 4
    except (ValueError, struct.error): return None
    return out

def _taa_unhide(env):
    """the Anti-Aliasing menu's TAA option ships with supported = 0, so the dropdown skips it; listed, it works as shipped:
    the game's own CameraVideoSettings.OnAntiAliasingChanged maps menu value 3 to URP's temporal anti-aliasing"""
    n = 0
    for o in env.objects:
        if o.type.name != 'MonoBehaviour': continue
        try: raw = o.get_raw_data()
        except Exception: continue
        if b'video/antialiasing' not in raw: continue
        opts = _aa_options(raw)
        if not opts: continue
        b = bytearray(raw); b[opts[3][4]] = 1   # taa.supported
        o.set_raw_data(bytes(b)); n += 1
    return n

def _unmip(P, st, keep, log):
    """put back to stock every bundle an older version rewrote that is not in `keep` (the texture mipmaps of v15-v19);
    the stock copy is removed once the game's file is byte-identical to it again"""
    n = 0; failed = []
    for f in sorted(set(st.get('applied', {})) | set(st.get('mod', {})) | set(st.get('out', {}))):
        if f in keep: continue
        gp, sp = os.path.join(P['bdir'], f), os.path.join(P['sdir'], f)
        if os.path.exists(sp) and os.path.exists(gp):
            ssha, gsha = _sha(sp), _sha(gp)
            ours = st.get('out', {}).get(f)
            updated = ours is not None and gsha not in (ssha, ours)   # neither stock nor ours: Steam replaced it, keep it
            if gsha != ssha and not updated:                          # the file this patcher wrote: put stock back
                if not _copy_back(sp, gp, log): failed.append(f); continue
                n += 1
            os.remove(sp)      # identical to the game's file now, or stale after an update
        for k in ('applied', 'out', 'mod'): st.get(k, {}).pop(f, None)
    # stock copies left by an interrupted run (copy made, file never rewritten): drop them when identical to the game's file
    if os.path.isdir(P['sdir']):
        for f in os.listdir(P['sdir']):
            if not f.endswith('.bundle') or f in keep or f in st.get('applied', {}): continue
            gp, sp = os.path.join(P['bdir'], f), os.path.join(P['sdir'], f)
            if os.path.exists(gp) and _sha(gp) == _sha(sp): os.remove(sp)
    for k in ('chars', 'mipb'): st.pop(k, None)
    if n: log("  %d asset bundles put back to stock (texture mipmaps are no longer part of the mod)." % n)
    return failed

def _catalog_records(cat_path):
    """{bundle file name without .bundle: (its record as a dict, offset and length of the record's text in the decoded
    m_ExtraDataString)} from an Addressables catalog.json. The record is reached through the catalog entry that names
    the file, so this does not depend on how the game names its bundle files."""
    j = json.load(open(cat_path, encoding='utf-8'))
    ids = j['m_InternalIds']; ed = base64.b64decode(j['m_EntryDataString']); x = base64.b64decode(j['m_ExtraDataString'])
    n = struct.unpack_from('<i', ed, 0)[0]; out = {}
    for k in range(n):
        iid, prov, dep, dh, di, pk, rt = struct.unpack_from('<7i', ed, 4 + 28 * k)
        sid = ids[iid]
        if not sid.endswith('.bundle') or di < 0: continue
        q = di + 1; q += 1 + x[q]; q += 1 + x[q]
        ln = struct.unpack_from('<i', x, q)[0]
        try: rec = json.loads(x[q + 4:q + 4 + ln].decode('utf-16-le'))
        except ValueError: continue
        out[sid.replace(chr(92), '/').split('/')[-1][:-7]] = (rec, q + 4, ln)
    return out

def _catalog_sizes(cat_path):
    """{bundle file name without .bundle: size}"""
    return {k: v[0].get('m_BundleSize') for k, v in _catalog_records(cat_path).items()}

def _hash_named(recs, name):
    """is this bundle's file named after its content hash (m_Hash)? Up to the game update of 2026-12-14 every file was, so
    a file that kept its name across an update had kept its content. Since then a file can keep its name with new content."""
    r = recs.get(name)
    return bool(r) and r[0].get('m_Hash') == name

def _heal_old(P, st, log):
    """stock copies set aside as .old by a game update (or by v24's first run after the update of 2026-10-16) whose bundle
    is still in the current catalog with the same size are still the originals: put them back as the stock copy and as
    the game's file, and redo their edits from them"""
    olds = [f for f in os.listdir(P['sdir'])] if os.path.isdir(P['sdir']) else []
    olds = [f for f in olds if f.endswith('.bundle.old')]
    if not olds: return
    try: recs = _catalog_records(P['scat']); sizes = {k: v[0].get('m_BundleSize') for k, v in recs.items()}
    except Exception as e: log("  (could not read the catalog to check the old stock copies: %r)" % (e,)); return
    n = 0
    for f in olds:
        name = f[:-4]; op = os.path.join(P['sdir'], f); sp = os.path.join(P['sdir'], name); gp = os.path.join(P['bdir'], name)
        if sizes.get(name[:-7]) != os.path.getsize(op): continue
        if not _hash_named(recs, name[:-7]): continue      # v0.30.1: name and size prove nothing when the name is not the content hash
        os.replace(op, sp)
        if os.path.exists(gp) and _sha(gp) != _sha(sp): _copy_back(sp, gp, log)
        for k in ('applied', 'out', 'mod'): st.get(k, {}).pop(name, None)
        n += 1
    if n:
        for k in ('labels', 'video'): st.pop(k, None)
        log("  %d original asset bundle(s) recovered from before the game update; the menu edits are redone from them." % n)

def patch_bundles(game, here, cfg, log, rep):
    want_lbl = bool(cfg.get('resolutions', True)); want_taa = bool(cfg.get('taa_menu', True))
    P = _bundle_paths(game, here)
    os.makedirs(P['sdir'], exist_ok=True)
    st = json.load(open(P['stp'])) if os.path.exists(P['stp']) else {}
    st.setdefault('applied', {}); st.setdefault('out', {})
    # stock catalog (refreshed when the game updates)
    csha = _sha(P['cat'])
    if not os.path.exists(P['scat']):
        shutil.copy2(P['cat'], P['scat'])
    elif 'cat_out' in st and csha not in (_sha(P['scat']), st['cat_out']):
        log("The game's asset catalog changed (game update): saving it as the new stock copy.")
        shutil.copy2(P['cat'], P['scat'])
        recs = _catalog_records(P['scat']); sizes = {k: v[0].get('m_BundleSize') for k, v in recs.items()}
        # a stock copy whose bundle keeps its name (= content hash) and size in the new catalog is still the original;
        # only bundles the update replaced or removed are set aside.
        # v0.30.1: where the name is not the content hash (the game since 2026-12-14), a bundle can keep name and size with
        # new content. Then the copy is the original only while the game's file is still that copy or what this patcher
        # made of it; a file Steam replaced makes the copy stale.
        for f in os.listdir(P['sdir']):
            if not f.endswith('.bundle'): continue
            sp, gp = os.path.join(P['sdir'], f), os.path.join(P['bdir'], f)
            same = sizes.get(f[:-7]) == os.path.getsize(sp)
            if same and not _hash_named(recs, f[:-7]) and os.path.exists(gp):
                gsha = _sha(gp); same = gsha == _sha(sp) or gsha == st.get('out', {}).get(f)
            if not same: os.replace(sp, sp + '.old')
        keep = {k: st[k] for k in ('labels', 'video') if k in st and all(sizes.get(b[:-7]) is not None for b in st[k])}
        st = {'applied': {}, 'out': {}}; st.update(keep)
    _heal_old(P, st, log)
    def edit_plan():
        e = {}
        if want_lbl:
            for f in st.get('labels', []): e.setdefault(f, []).append('lbl')
        if want_taa:
            for f in st.get('video', []): e.setdefault(f, []).append('taa')
        return e
    failed = _unmip(P, st, set(edit_plan()), log)
    _save_state(st, P['stp'])
    if not (want_lbl or want_taa) and not st['applied']:
        if os.path.exists(P['scat']) and _sha(P['cat']) != _sha(P['scat']): shutil.copy2(P['scat'], P['cat'])
        st.pop('cat_out', None); _save_state(st, P['stp'])
        rep['menu_text'] = 'off (stock names)' + (', %d bundle(s) still locked, click Apply again' % len(failed) if failed else '')
        rep['taa_menu'] = 'off'; return
    if want_lbl or want_taa:
        if not ensure_packages(log):
            rep['menu_text'] = rep['taa_menu'] = 'SKIPPED (package missing)'; return
        import UnityPy, gc
        names = sorted(f for f in os.listdir(P['bdir']) if f.endswith('.bundle'))
        src_of = lambda f: os.path.join(P['sdir'], f) if os.path.exists(os.path.join(P['sdir'], f)) else os.path.join(P['bdir'], f)
        need = [k for k, w in (('labels', want_lbl), ('video', want_taa)) if w and k not in st]
        if need:
            lb, vd = _scan_bundles(names, src_of, need, log)
            if 'labels' in need: st['labels'] = lb
            if 'video' in need: st['video'] = vd
            _save_state(st, P['stp'])
    edits = edit_plan()
    tag = lambda e: '%d:%s' % (BUNDLE_VER, ','.join(sorted(e)))
    nlbl = ntaa = 0
    for f in sorted(set(edits) | set(st['applied'])):
        gp, sp = os.path.join(P['bdir'], f), os.path.join(P['sdir'], f)
        if not os.path.exists(gp): continue
        gsha = _sha(gp)
        if os.path.exists(sp) and f in st['out'] and gsha not in (_sha(sp), st['out'][f]):
            shutil.copy2(gp, sp); st['applied'].pop(f, None); st['out'].pop(f, None)   # game updated this bundle
        want = edits.get(f)
        if want and st['applied'].get(f) == tag(want) and st['out'].get(f) == gsha:
            md = (st.get('mod') or {}).get(f) or {}
            nlbl += bool(isinstance(md, dict) and md.get('lbl')); ntaa += bool(isinstance(md, dict) and md.get('taa')); continue
        if not want:
            if os.path.exists(sp) and gsha != _sha(sp) and not _copy_back(sp, gp, log): failed.append(f); continue
            st['applied'].pop(f, None); st['out'].pop(f, None); continue
        # always work from the stock copy: UnityPy keeps the file it loaded open, and Windows refuses to replace an open file
        if not os.path.exists(sp): shutil.copy2(gp, sp)
        env = UnityPy.load(sp); done = {}
        if 'lbl' in want: done['lbl'] = _relabel(env)
        if 'taa' in want: done['taa'] = _taa_unhide(env)
        if any(done.values()):
            tmp = gp + '.tmp'
            with open(tmp, 'wb') as fo: fo.write(env.file.save(packer='lz4'))
            del env; gc.collect()
            if not _replace(tmp, gp, log): failed.append(f); continue
            log("  %s: %s" % (f[:12], ', '.join(x for x in ((done.get('lbl') and '%d menu texts' % done['lbl']),
                                                            (done.get('taa') and 'TAA listed in the Anti-Aliasing menu')) if x)))
        else:
            del env; gc.collect()
            if gsha != _sha(sp) and not _copy_back(sp, gp, log): failed.append(f); continue
        st['applied'][f] = tag(want); st['out'][f] = _sha(gp); st.setdefault('mod', {})[f] = {k: bool(v) for k, v in done.items()}
        nlbl += bool(done.get('lbl')); ntaa += bool(done.get('taa'))
        _save_state(st, P['stp'])
    # catalog: rewritten from the stock one, CRC cleared for every bundle that differs from stock (same-length edit, offsets stay valid)
    modified = set(f[:-7] for f in st['applied'] if os.path.exists(os.path.join(P['sdir'], f))
                   and st['out'].get(f) != _sha(os.path.join(P['sdir'], f)))
    text = open(P['scat'], encoding='utf-8').read()
    km = re.search(r'"m_ExtraDataString":"([^"]*)"', text)
    x = bytearray(base64.b64decode(km.group(1)))
    # v0.30.1: a bundle's record is found through its file name, no longer by m_Hash == file name (not true since the game
    # update of 2026-12-14: 0.30.0 warned there that none of the edited bundles was in the catalog). The CRC is cleared
    # only where the game has one; it ships 0 (no check) for every bundle, so the catalog usually stays as it is.
    recs = _catalog_records(P['scat']); crc = re.compile(r'"m_Crc":(\d+)'); nfound = 0
    for name in sorted(modified):
        r = recs.get(name)
        if not r: continue
        nfound += 1; q, ln = r[1], r[2]
        rt = bytes(x[q:q + ln]).decode('utf-16-le'); mm = crc.search(rt)
        if mm and mm.group(1).strip('0'):
            rt = rt[:mm.start(1)] + '0' + ' ' * (len(mm.group(1)) - 1) + rt[mm.end(1):]
            x[q:q + ln] = rt.encode('utf-16-le')
    if nfound < len(modified):
        log("  Warning: %d modified bundle(s) not found in the catalog; they may fail to load." % (len(modified) - nfound))
    text = text[:km.start(1)] + base64.b64encode(bytes(x)).decode() + text[km.end(1):]
    with open(P['cat'] + '.tmp', 'w', encoding='utf-8', newline='') as fo: fo.write(text)
    if not _replace(P['cat'] + '.tmp', P['cat'], log): raise PermissionError('catalog.json could not be replaced')
    st['cat_out'] = _sha(P['cat'])
    _save_state(st, P['stp'])
    rep['menu_text'] = ('ON (%d languages)' % nlbl) if want_lbl else 'off (stock names)'
    rep['taa_menu'] = ('ON' if ntaa else 'NOT FOUND (skipped)') if want_taa else 'off'
    if failed: rep['menu_text'] += ', %d bundle(s) could not be written, click Apply again' % len(failed)

# ============================================================================
#  Settings window (python belmont_patcher.py --gui, or double-click Install.bat)
# ============================================================================
# (key, label, description) = a tick box; (key, label, description, [(text, value), ...]) = a drop-down
GUI_GROUPS = [
    ("Image Quality", [
        ('resolutions', "Improved Resolutions", "Adds additional resolutions and forces the game to render beyond 4K instead of upscaling"),
        ('ultrawide', "Ultra-Wide Rendering (Experimental)", "The ultra-wide entries render at their own width instead of a 16:9 image with black bars"),
        ('taa_menu', "TAA in the Anti-Aliasing Menu", "The game's hidden temporal anti-aliasing becomes a 4th entry after None, FXAA and SMAA"),
        ('smaa_high', "SMAA High", "SMAA quality High instead of Low"),
        ('reflection_aa', "Anti-Aliasing in Reflections", "Water and mirror reflections (very bright reflected lights may look a touch dimmer)",
         [("Off (stock)", 'off'), ("SMAA", 'smaa'), ("TAA (experimental)", 'taa')]),
    ]),
    ("Graphics", [
        ('shadow_quality', "Better Shadows", "Soft shadows, higher shadow resolution"),
        ('reflection_shadows', "Shadows in Reflections", "Water and mirror reflections show shadows (costs GPU time)"),
        ('lightshaft_quality', "Better Light Shafts", "Full resolution, 32 samples"),
        ('anisotropic_16x', "16x Anisotropic Filtering", "Sharper textures at an angle"),
    ]),
    ("Camera", [
        ('camera_zoom', "Closer Camera", "Characters larger on screen; boss arenas and the wide areas keep the game's own framing"),
        ('camera_toggle', "F8 Switches to the Stock Camera in Game", "Pull back to the game's wider view when you need to see more of the room; a sound confirms each switch"),
    ]),
    ("Motion", [
        ('smooth_motion', "Smooth Motion", "Moving objects, prop animations, cutscene camera and walking drawn at your frame rate"),
        ('low_latency', "Low Latency (Experimental)", "Fewer frames wait for the graphics card, trimming a few milliseconds of input lag. Can cost a little frame rate when the GPU is at its limit"),
    ]),
    ("Gameplay", [
        ('skip_splash', "Skip Startup Logos", "Boot straight to the title screen (first-launch setup screens still appear)"),
        ('dialogue_preload', "Dialogue Preload", "No hitch on the first line of a conversation"),
        ('font_preload', "Font Preload", "Removes hitching in the game from font loading"),
    ]),
]
GUI_COLUMNS = [["Image Quality", "Graphics", "Gameplay"], ["Camera", "Motion"]]
GUI_SUB = {'ultrawide': 'resolutions'}   # sub-option: indented, greyed out while its parent is unticked
# extra note lines under an option's description
GUI_NOTES = {'resolutions': "Above 4K (DSR/VSR): set your Windows desktop to that resolution and use borderless fullscreen. "
                            "Exclusive Fullscreen works too, but resets after alt-tab. To restore it, pick another resolution "
                            "in the game menu, then yours again."}
SIM_CHOICES = [("30 Hz (original, recommended)", 1),
               ("120 Hz input, stock movement (experimental)", 4),
               ("60 Hz input, stock movement (experimental)", 2)]
LOG_LINES, LOG_MIN_LINES = 12, 5   # the log's height in text lines: normally / on a screen too short for the whole window

def run_gui():
    import threading, queue, traceback
    import tkinter as tk
    import tkinter.font as tkfont
    from tkinter import ttk, filedialog, messagebox
    from tkinter.scrolledtext import ScrolledText
    cfg = load_cfg()
    root = tk.Tk(); root.title("Belmont Patcher %s by %s (made with AI assistance)" % (PATCHER_VERSION, PATCHER_AUTHOR))
    root.withdraw()   # shown further down, once its size is known
    try: scale = max(1.0, root.winfo_fpixels('1i') / 96.0)   # pixel sizes follow the display scaling (fonts already do)
    except Exception: scale = 1.0
    wrap = int(360 * scale)
    q = queue.Queue()
    def glog(*a): q.put(' '.join(str(x) for x in a))
    game = [find_game()]
    # v0.30.1, small screens (Steam Deck 1280x800, laptops with display scaling; first reported and fixed by Theadrill on
    # GitHub): the game folder row, the buttons and the log are always in view. Where the screen is too short for the whole
    # window the log gets shorter first, then the options scroll. Rows of 'top': 0 game folder, 1 options, 2 buttons,
    # 3 log; its column 1 is the right margin, where the options' scroll bar appears when it is needed.
    top = ttk.Frame(root); top.pack(fill='both', expand=True)
    gf = ttk.Frame(top); gf.grid(row=0, column=0, sticky='ew')
    ttk.Label(gf, text="Game folder:").pack(side='left')
    gvar = tk.StringVar(value=game[0] or "(not found, click Browse)")
    ttk.Label(gf, textvariable=gvar, foreground='#555').pack(side='left', padx=6, fill='x', expand=True)
    def browse():
        d = filedialog.askdirectory(title="Select the Castlevania Belmont's Curse game folder")
        if d and is_game_dir(d): game[0] = os.path.abspath(d); gvar.set(game[0])
        elif d: messagebox.showerror("Belmont Patcher", "That folder doesn't contain GameAssembly.dll and the game's _Data folder.")
    ttk.Button(gf, text="Browse...", command=browse).pack(side='right')
    vars_, choices, boxes = {}, {}, {}
    small = ('Segoe UI', 8)
    canvas = tk.Canvas(top, highlightthickness=0, borderwidth=0, takefocus=0); canvas.grid(row=1, column=0, sticky='nsew', pady=(8, 4))
    try: canvas.configure(background=ttk.Style().lookup('TFrame', 'background'))
    except Exception: pass
    vbar = ttk.Scrollbar(top, orient='vertical', command=canvas.yview)
    body = ttk.Frame(canvas); body_id = canvas.create_window(0, 0, window=body, anchor='nw')
    groups = dict(GUI_GROUPS)
    def tip(parent, text, indent=0): ttk.Label(parent, text=text, foreground='#777', font=small, wraplength=wrap, justify='left').pack(anchor='w', padx=(int(24 * scale) + indent, 0))
    for col, titles in enumerate(GUI_COLUMNS):
        for row, title in enumerate(titles):
            lf = ttk.LabelFrame(body, text=title, padding=6)
            lf.grid(row=row, column=col, sticky='nsew', padx=4, pady=4)
            if title == "Motion":
                sf = ttk.Frame(lf); sf.pack(anchor='w', pady=(0, 2))
                ttk.Label(sf, text="Input Rate").pack(side='left')
                cur = int(cfg.get('sim_rate', 1) or 1)
                svar = tk.StringVar(value=next((n for n, v in SIM_CHOICES if v == cur), SIM_CHOICES[0][0]))
                ttk.Combobox(sf, textvariable=svar, values=[n for n, _ in SIM_CHOICES], state='readonly', width=40).pack(side='left', padx=6)
                tip(lf, "The rate the game runs at. 120 Hz makes Rose react to your inputs sooner; everything else keeps its stock timing")
            for item in groups[title]:
                key, label, text = item[:3]; indent = int(18 * scale) if key in GUI_SUB else 0
                if len(item) > 3:
                    opts = item[3]; cur = cfg.get(key)
                    cf = ttk.Frame(lf); cf.pack(anchor='w', pady=(4, 0))
                    ttk.Label(cf, text=label).pack(side='left')
                    v = tk.StringVar(value=next((n for n, val in opts if val == cur), opts[0][0])); choices[key] = (v, opts)
                    ttk.Combobox(cf, textvariable=v, values=[n for n, _ in opts], state='readonly', width=18).pack(side='left', padx=6)
                else:
                    v = tk.BooleanVar(value=bool(cfg.get(key, True))); vars_[key] = v
                    boxes[key] = ttk.Checkbutton(lf, text=label, variable=v); boxes[key].pack(anchor='w', padx=(indent, 0))
                tip(lf, text, indent)
                if key in GUI_NOTES: tip(lf, GUI_NOTES[key], indent)
                if key == 'camera_zoom':
                    zf = ttk.Frame(lf); zf.pack(anchor='w', pady=(0, 2), padx=(int(24 * scale), 0))
                    ttk.Label(zf, text="Zoom factor (1.0 = stock)", font=small).pack(side='left')
                    zvar = tk.StringVar(value=str(cfg.get('camera_zoom_factor', 1.25)))
                    ttk.Spinbox(zf, from_=1.0, to=1.6, increment=0.05, width=6, textvariable=zvar).pack(side='left', padx=4)
    def sync_subs(*_):
        for sub, parent in GUI_SUB.items(): boxes[sub].state(['!disabled'] if vars_[parent].get() else ['disabled'])
    for parent in set(GUI_SUB.values()): vars_[parent].trace_add('write', sync_subs)
    sync_subs()
    body.columnconfigure(0, weight=1); body.columnconfigure(1, weight=1)
    bf = ttk.Frame(top); bf.grid(row=2, column=0, sticky='ew', pady=6)
    mono = ('Consolas', 9)
    logw = ScrolledText(top, height=LOG_LINES, font=mono, state='disabled'); logw.grid(row=3, column=0, sticky='nsew')
    top.columnconfigure(0, weight=1)
    def yset(lo, hi):   # the scroll bar is there only while some of the options are out of view
        vbar.set(lo, hi)
        if float(lo) <= 0.0 and float(hi) >= 1.0: vbar.grid_remove()
        else: vbar.grid(row=1, column=1, sticky='ns', pady=(8, 4))
    canvas.configure(yscrollcommand=yset)
    body.bind('<Configure>', lambda e: canvas.configure(scrollregion=(0, 0, e.width, e.height)))
    canvas.bind('<Configure>', lambda e: canvas.itemconfigure(body_id, width=max(e.width, body.winfo_reqwidth())))
    def scroll_to(y):   # puts pixel row y of the options at the top of the view (as far as they scroll)
        h = body.winfo_reqheight(); canvas.yview_moveto(min(max(y, 0), max(h - canvas.winfo_height(), 0)) / float(max(h, 1)))
    wheel = [0.0]
    def on_wheel(e):
        # The wheel over the options scrolls them, and nothing else: Tk's own wheel bindings change the value of a
        # drop-down or of the zoom box under the pointer, so a setting could change unnoticed on the way down the list
        # ('break' keeps those bindings from running). Small steps (precision touchpads) add up instead of rounding to 0.
        d = 120 if e.num == 4 else -120 if e.num == 5 else e.delta   # X11 sends buttons 4 and 5 instead of a delta
        if body.winfo_reqheight() > canvas.winfo_height():
            wheel[0] -= d * 48 * scale / 120.0
            px = int(round(wheel[0])); wheel[0] -= px
            if px: scroll_to(canvas.canvasy(0) + px)
        else: wheel[0] = 0.0
        return 'break'
    def on_tab(e):   # an option reached with the Tab key scrolls into view
        try:
            y = e.widget.winfo_rooty() - body.winfo_rooty(); h = e.widget.winfo_height(); cur = canvas.canvasy(0); view = canvas.winfo_height()
            if y < cur: scroll_to(y - 4)
            elif y + h > cur + view: scroll_to(y + h + 4 - view)
        except Exception: pass
    def wheel_tag(w):
        w.bindtags(('BelmontOptions',) + tuple(w.bindtags()))
        for c in w.winfo_children(): wheel_tag(c)
    wheel_tag(canvas)
    root.bind_class('BelmontOptions', '<MouseWheel>', on_wheel); root.bind_class('BelmontOptions', '<<TraverseIn>>', on_tab)
    if root.tk.call('tk', 'windowingsystem') == 'x11':
        root.bind_class('BelmontOptions', '<Button-4>', on_wheel); root.bind_class('BelmontOptions', '<Button-5>', on_wheel)
    busy = [False]
    def collect():
        c = dict(cfg)
        for k, v in vars_.items(): c[k] = bool(v.get())
        for k, (v, opts) in choices.items(): c[k] = dict(opts).get(v.get(), opts[0][1])
        try: c['camera_zoom_factor'] = max(1.0, min(2.0, float(zvar.get())))
        except ValueError: pass
        c['sim_rate'] = dict(SIM_CHOICES).get(svar.get(), 1)
        return c
    def work(fn):
        try: fn()
        except Exception as e:
            glog("ERROR: %s" % e); glog(traceback.format_exc())
        finally: q.put(None)
    def start(kind):
        if busy[0]: return
        if not game[0]: messagebox.showerror("Belmont Patcher", "Select the game folder first (Browse...)."); return
        if kind == 'install':
            c = collect(); save_cfg(c)
            glog("=== Applying ==="); fn = lambda: install(game[0], c, glog)
        elif kind == 'packages':
            glog("=== Installing the Python packages the patcher needs ===")
            def fn():
                if ensure_packages(glog): glog("All packages are present.")
        else:
            if not messagebox.askyesno("Belmont Patcher", "Restore all original game files?"): return
            glog("=== Restoring the original game files ==="); fn = lambda: uninstall(game[0], glog)
        busy[0] = True
        for b in btns: b.state(['disabled'])
        threading.Thread(target=work, args=(fn,), daemon=False).start()
    btns = [ttk.Button(bf, text="Apply", command=lambda: start('install')),
            ttk.Button(bf, text="Restore to Original", command=lambda: start('uninstall')),
            ttk.Button(bf, text="Install Python/Packages", command=lambda: start('packages'))]
    btns[0].pack(side='left'); btns[1].pack(side='left', padx=8); btns[2].pack(side='left')
    ttk.Label(bf, text="Close the game before applying.", foreground='#777').pack(side='right')
    # v0.29.2: the window's log is also appended to install_log.txt next to this script, for bug reports (written here, on
    # the window's thread; a folder that can't be written to just leaves the window as the only copy)
    logf = [None]
    def flog(m):
        if logf[0] is False: return
        try:
            if logf[0] is None:
                import time
                logf[0] = open(os.path.join(here_dir(), 'install_log.txt'), 'a', encoding='utf-8', errors='replace')
                logf[0].write('\n=== %s  Belmont Patcher %s ===\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), PATCHER_VERSION))
            logf[0].write(m + '\n'); logf[0].flush()
        except Exception: logf[0] = False
    def pump():
        try:
            while True:
                m = q.get_nowait()
                if m is None:
                    busy[0] = False
                    for b in btns: b.state(['!disabled'])
                    continue
                logw.configure(state='normal'); logw.insert('end', m + '\n'); logw.see('end'); logw.configure(state='disabled')
                flog(m)
        except queue.Empty: pass
        root.after(100, pump)
    pump()
    if not game[0]: glog("Game folder not found. Put this folder inside the game folder, or click Browse.")
    else:
        glog("Ready. Choose your options and click Apply.")
        try:
            import importlib.util
            missing = [pip for mod, pip in BUNDLE_PKGS if importlib.util.find_spec(mod) is None]
        except Exception: missing = []
        if missing: glog("The first Apply downloads the Python packages the patcher needs (%s). Internet is needed once." % ", ".join(m.split('>')[0].split('<')[0] for m in missing))
    def on_close():
        if busy[0]:
            messagebox.showwarning("Belmont Patcher", "Still working. Please wait until the log says Done, then close the window.")
            return
        root.destroy()
        if logf[0]:
            try: logf[0].close()
            except Exception: pass
    root.protocol("WM_DELETE_WINDOW", on_close)
    def screen_room():
        # The largest size the inside of the window can have on this screen, and where the window goes. Windows: from the
        # work area (the screen without the taskbar) and the real sizes of the window frame, centred; elsewhere an
        # estimate, and the desktop places the window.
        try:
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32; r = wintypes.RECT()
            if not u.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0): raise OSError('work area')   # SPI_GETWORKAREA
            edge = u.GetSystemMetrics(33) + u.GetSystemMetrics(92)   # SM_CYSIZEFRAME + SM_CXPADDEDBORDER: the resize border
            frame = u.GetSystemMetrics(4) + 2 * edge                  # SM_CYCAPTION: the title bar, plus the border above and below
            aw, ah = r.right - r.left, r.bottom - r.top
            if aw < 200 or ah < 200 or not 0 <= edge < 100 or not 0 < frame < 300: raise OSError('metrics')
            return aw - 2 * edge, ah - frame, lambda w, h: '+%d+%d' % (r.left + (aw - w - 2 * edge) // 2, r.top + (ah - h - frame) // 2)
        except Exception:
            return root.winfo_screenwidth() - int(24 * scale), root.winfo_screenheight() - int(90 * scale), lambda w, h: ''
    # the window opens with everything at its natural size (as before 0.30.1) where the screen has the room; where it has
    # not, the log row gives way first (weight 1000 against 1, down to LOG_MIN_LINES), then the options row (they scroll)
    try:
        root.update_idletasks()
        pad = max(10, vbar.winfo_reqwidth())
        top.configure(padding=(pad, 10, 0, 10)); top.columnconfigure(1, minsize=pad)
        bw, bh = body.winfo_reqwidth(), body.winfo_reqheight(); canvas.configure(width=bw, height=bh, scrollregion=(0, 0, bw, bh))
        opt_min = min(bh, int(150 * scale)); log_cut = (LOG_LINES - LOG_MIN_LINES) * tkfont.Font(root=root, font=mono).metrics('linespace')
        top.rowconfigure(1, weight=1, minsize=opt_min + 12)
        top.rowconfigure(3, weight=1000, minsize=max(logw.frame.winfo_reqheight() - log_cut, 20))
        root.update_idletasks()
        nat_w, nat_h = root.winfo_reqwidth(), root.winfo_reqheight()
        max_w, max_h, place = screen_room()
        w, h = min(nat_w, max_w), min(nat_h, max_h)
        root.minsize(w, min(nat_h - (bh - opt_min) - log_cut, max_h))
        root.geometry('%dx%d%s' % (w, h, place(w, h)))
    except Exception as e: glog("(window size: %s)" % e)   # the window still opens, at whatever size Tk gives it
    root.deiconify()
    root.mainloop()


if __name__ == '__main__':
    main()
