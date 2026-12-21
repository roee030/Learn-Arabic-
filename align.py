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
    """Return list of (time, skeleton_word) in speech order, without rolling duplicates."""
    txt = open(path, encoding='utf-8').read()
    word_level = '<c>' in txt
    cues, cur = [], None
    for line in txt.split('\n'):
        m = re.match(r'\s*([\d:.]+)\s+-->\s+([\d:.]+)', line)
        if m:
            cur = [ts(m.group(1)), ts(m.group(2)), []]
            cues.append(cur)
        elif cur is not None and line.strip():
            cur[2].append(line)
    words, last = [], ''
    for start, end, body in cues:
        if word_level:
            for line in body:
                if not re.search(r'<\d', line) and '<c>' not in line:
                    continue  # rolling copy of the previous line
                parts = re.split(r'<(\d[\d:.]*)>', line)
                t = start
                for k, p in enumerate(parts):
                    if k % 2:
                        t = ts(p)
                    else:
                        for w in re.sub(r'<[^>]+>', ' ', p).split():
                            if ar_skel(w):
                                words.append((t, ar_skel(w)))
        else:
            text = ' '.join(re.sub(r'<[^>]+>', '', l) for l in body).strip()
            if not text or text == last:
                continue
            new = text[len(last):] if text.startswith(last) else text
            last = text
            toks = [w for w in new.split() if ar_skel(w)]
            for k, w in enumerate(toks):
                words.append((start + (end - start) * k / max(len(toks), 1), ar_skel(w)))
    return words

def sim(a, b):
    if a == b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()

def align(lines, words):
    """Word-level global alignment (Needleman-Wunsch) between lesson words and caption words.
    Returns (start time per line, share of lesson words matched, per-line matched flag)."""
    hw, hl = [], []
    for i, l in enumerate(lines):
        for w in l['tr'].replace('(לא ברור)', ' ').split():
            k = he_skel(w)
            if k:
                hw.append(k); hl.append(i)
    aw = [w for _, w in words]
    n, m = len(hw), len(aw)
    G = -0.45
    S = [[0.0] * (m + 1) for _ in range(n + 1)]
    B = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        S[i][0] = i * G; B[i][0] = 1
    for j in range(1, m + 1):
        S[0][j] = j * G; B[0][j] = 2
    for i in range(1, n + 1):
        Si, Sp, Bi, h = S[i], S[i - 1], B[i], hw[i - 1]
        for j in range(1, m + 1):
            d = Sp[j - 1] + (sim(h, aw[j - 1]) * 2 - 0.8)
            u = Sp[j] + G
            l = Si[j - 1] + G
            if d >= u and d >= l:
                Si[j] = d; Bi[j] = 0
            elif u >= l:
                Si[j] = u; Bi[j] = 1
            else:
                Si[j] = l; Bi[j] = 2
    pair = [None] * n
    i, j = n, m
    while i > 0 or j > 0:
        b = B[i][j]
        if b == 0:
            if sim(hw[i - 1], aw[j - 1]) >= 0.5:
                pair[i - 1] = j - 1
            i -= 1; j -= 1
        elif b == 1:
            i -= 1
        else:
            j -= 1
    out, ok = [None] * len(lines), [False] * len(lines)
    def anchor(k):
        j = pair[k]
        if j is None:
            return False
        r = sim(hw[k], aw[j])
        return r >= 0.67 and (len(hw[k]) >= 3 or r == 1)
    pos = {}
    for k, li in enumerate(hl):
        pos.setdefault(li, []).append(k)
    j_prev = -1  # last caption word used by earlier lines
    lastj = [-1] * len(lines)
    for li in range(len(lines)):
        ks = pos.get(li, [])
        anchors = [(off, k) for off, k in enumerate(ks) if anchor(k)]
        if anchors:
            off, k = anchors[0]
            j = max(j_prev + 1, pair[k] - off)
            j = min(j, pair[k])
            out[li] = round(max(0, words[j][0] - 0.2), 2); ok[li] = True
            j_prev = max(j_prev, max(pair[k] for _, k in anchors))
        lastj[li] = j_prev
    # unmatched lines (music, unclear bits): just after the previous line's last spoken word
    for li in range(len(lines)):
        if out[li] is None:
            j = lastj[li - 1] if li else -1
            t = words[j][0] + 0.6 if j >= 0 else 0
            nxt = next((out[k] for k in range(li + 1, len(lines)) if out[k] is not None), None)
            if nxt is not None and t >= nxt:
                prev = out[li - 1] if li else 0
                t = (prev + nxt) / 2
            out[li] = round(t, 2)
    for k in range(1, len(out)):
        out[k] = max(out[k], out[k - 1])
    return out, sum(p is not None for p in pair) / max(n, 1), ok, pair, hw, hl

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
        t, r, ok, *_ = align(v['lines'], words)
        res[v['id']] = t
        print(v['id'], os.path.basename(files[0]), 'lines', len(t), 'words matched %.0f%%' % (r * 100),
              'lines unmatched', ok.count(False), t[:6])
    os.makedirs(os.path.dirname(tpath), exist_ok=True)
    json.dump(res, open(tpath, 'w', encoding='utf-8'))

if __name__ == '__main__':
    main()
