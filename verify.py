"""Check timings: for each line, compare its text to the caption words spoken in its time window.
Usage: python verify.py ../lessons/<date>.md <vtt_dir>   (reads timings/<date>.json)"""
import difflib, glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from align import parse_vtt, he_skel
from build import parse

def check(lines, t, words):
    bad = []
    for i, l in enumerate(lines):
        nx = t[i + 1] if i + 1 < len(t) else 1e9
        win = ''.join(w for tt, w in words if t[i] - 0.3 <= tt < nx - 0.3)
        h = he_skel(l['tr'])
        r = difflib.SequenceMatcher(None, h, win, autojunk=False).ratio() if h else 1
        if r < 0.55 and len(h) > 8:
            bad.append((i, round(r, 2)))
    return bad

if __name__ == '__main__':
    src, vdir = sys.argv[1], sys.argv[2]
    date = os.path.basename(src)[:-3]
    here = os.path.dirname(os.path.abspath(__file__))
    T = json.load(open(os.path.join(here, 'timings', date + '.json'), encoding='utf-8'))
    for v in parse(open(src, encoding='utf-8').read()):
        f = sorted(glob.glob(os.path.join(vdir, v['id'] + '*.vtt')), key=lambda f: ('orig' not in f, 'auto' in f))
        if v['id'] not in T or not f:
            print(date, v['id'], 'NO TIMINGS'); continue
        bad = check(v['lines'], T[v['id']], parse_vtt(f[0]))
        print(date, v['id'], 'lines', len(v['lines']), 'suspicious', bad)
