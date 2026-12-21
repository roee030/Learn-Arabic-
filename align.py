"""Align lesson lines to YouTube caption timing.

Usage: python align.py ../lessons/<date>.md <vtt_dir>
<vtt_dir> holds <videoId>*.vtt (Arabic YouTube captions, manual or auto, as yt-dlp saves them).
Writes timings/<date>.json: {videoId: [start seconds per lesson line]} and prints a report.
Lesson lines are Hebrew-letter transliterations of the captions, in order, so both sides are
reduced to a consonant skeleton and matched with difflib.
"""
import difflib, glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

AR = dict(zip('اأإآبتثجحخدذرزسشصضطظعغفقكلمنهةويىءئؤ',
              'אאאאבתתגחחדדרזסשצצטטעעפקכלמנההויאאיו'))
FINAL = str.maketrans('ךםןףץ', 'כמנפצ')

def ar_skel(t):
    return ''.join(AR.get(c, '') for c in t)

def he_skel(t):
    t = t.replace('(לא ברור)', '')
    t = re.sub(r'[\u0591-\u05C7]', '', t).translate(FINAL)
    return ''.join(c for c in t if '\u05d0' <= c <= '\u05ea')

def ts(x):
    h, m, s = x.split(':') if x.count(':') == 2 else ('0',) + tuple(x.split(':'))
    return int(h) * 3600 + int(m) * 60 + float(s)

def parse_vtt(path):
    """Return list of (time, skeleton_chunk) in speech order, without rolling duplicates."""
    txt = open(path, encoding='utf-8').read()
    words = []
    blocks = re.split(r'\n\s*\n', txt)
    word_level = '<c>' in txt
    last = ''
    for b in blocks:
        m = re.search(r'([\d:.]+)\s+-->\s+([\d:.]+)', b)
        if not m:
            continue
        start, end = ts(m.group(1)), ts(m.group(2))
        body = b[m.end():].strip().split('\n')
        if word_level:
            for line in body:
                if '<c>' not in line and not re.search(r'<\d', line):
                    continue  # rolling copy of the previous line
                parts = re.split(r'<(\d[\d:.]*)>', line)
                t = start
                for k, p in enumerate(parts):
                    if k % 2:
                        t = ts(p)
                    else:
                        w = re.sub(r'<[^>]+>', '', p)
                        if ar_skel(w):
                            words.append((t, ar_skel(w)))
        else:
            text = ' '.join(re.sub(r'<[^>]+>', '', l) for l in body).strip()
            if not text or text == last:
                continue
            new = text[len(last):] if text.startswith(last) else text
            last = text
            toks = new.split()
            for k, w in enumerate(toks):
                if ar_skel(w):
                    words.append((start + (end - start) * k / max(len(toks), 1), ar_skel(w)))
    return words

def align(lines, words):
    A, at = '', []
    for t, w in words:
        A += w; at += [t] * len(w)
    H, starts = '', []
    for l in lines:
        starts.append(len(H)); H += he_skel(l['tr'])
    sm = difflib.SequenceMatcher(None, H, A, autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size]
    def map_pos(p):
        # nearest matched character at or after p in H, else before
        best = None
        for b in blocks:
            if b.a + b.size > p:
                best = b.b + max(0, p - b.a); break
        if best is None and blocks:
            b = blocks[-1]; best = b.b + b.size - 1
        return min(best or 0, len(A) - 1)
    out = []
    for p in starts:
        out.append(round(max(0, at[map_pos(p)] - 0.15), 2) if A else 0)
    for k in range(1, len(out)):  # keep monotonic
        out[k] = max(out[k], out[k - 1])
    ratio = sum(b.size for b in blocks) / max(len(H), 1)
    return out, ratio

def main():
    from build import parse  # noqa
    src, vdir = sys.argv[1], sys.argv[2]
    date = os.path.basename(src)[:-3]
    videos = parse(open(src, encoding='utf-8').read())
    here = os.path.dirname(os.path.abspath(__file__))
    tpath = os.path.join(here, 'timings', date + '.json')
    res = json.load(open(tpath, encoding='utf-8')) if os.path.exists(tpath) else {}
    for v in videos:
        files = sorted(glob.glob(os.path.join(vdir, v['id'] + '*.vtt')), key=lambda f: ('orig' not in f, 'auto' in f))
        if not files:
            print(v['id'], 'NO VTT'); continue
        words = parse_vtt(files[0])
        t, r = align(v['lines'], words)
        res[v['id']] = t
        print(v['id'], os.path.basename(files[0]), 'lines', len(t), 'match %.0f%%' % (r * 100), t[:6])
    os.makedirs(os.path.dirname(tpath), exist_ok=True)
    json.dump(res, open(tpath, 'w', encoding='utf-8'))

if __name__ == '__main__':
    main()
