"""Turn a lesson markdown file into player data.

Usage: python build.py ../lessons/2026-12-20.md [timings.json] [--review]
timings (optional, default player/timings/<date>.json): {"<videoId>": [start_seconds_of_line_1, line_2, ...]}
Without timings, line start times are estimated from text length.
"""
import json, re, sys, os

def parse(md):
    videos, cur = [], None
    lines = md.split('\n')
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.strip() == '---' and cur:
            break
        m = re.match(r'^## \d+\.\s*(.*?)\s*\((\d+):(\d\d)\)\s*$', l)
        if m:
            cur = {'title': m.group(1), 'duration': int(m.group(2)) * 60 + int(m.group(3)), 'lines': [], 'about': ''}
            videos.append(cur)
        elif cur is not None:
            u = re.search(r'(?:v=|youtu\.be/|shorts/)([\w-]{11})', l)
            if u and 'id' not in cur:
                cur['id'] = u.group(1)
            elif re.match(r'^-\s*\d+:\d\d\s*[–-]\s*\d+:\d\d\s*:', l.strip()):
                # timed walkthrough section: "- 0:24–0:46: what is said there" (Claude's own words)
                g = re.match(r'^-\s*(\d+):(\d\d)\s*[–-]\s*(\d+):(\d\d)\s*:\s*(.*)$', l.strip())
                cur.setdefault('guide', []).append({'tr': '▸ %s:%s–%s:%s' % g.group(1, 2, 3, 4), 'he': g.group(5), 'note': '',
                    't': int(g.group(1)) * 60 + int(g.group(2)), 'guide': True})
            elif re.match(r'^\*\*[^*]+:\*\*\s*$', l.strip()):
                pass  # a section header such as "**מה אומרים, לפי הזמן:**"
            elif re.match(r'^([—–-]\s*)?\*\*.+\*\*\s*$', l.strip()):
                # a spoken line; a speaker dash may sit inside or before the bold
                m = re.match(r'^([—–-]\s*)?\*\*(.+)\*\*\s*$', l.strip())
                tr = ('— ' if m.group(1) else '') + m.group(2).strip()
                he = lines[i + 1].strip() if i + 1 < len(lines) else ''
                note = ''
                nm = re.search(r'(\s*\([^()]*\))+\s*$', he)
                if nm and nm.start() > 0:
                    note = he[nm.start():].strip()
                    he = he[:nm.start()].strip()
                cur['lines'].append({'tr': tr, 'he': he, 'note': note})
                i += 1
            elif l.strip() and not cur['lines'] and 'id' in cur and not cur['about']:
                cur['about'] = l.strip()
        i += 1
    return [v for v in videos if 'id' in v and v['lines']]

def estimate(v):
    w = [max(len(x['tr']), 8) for x in v['lines']]
    start, end = 0.5, max(v['duration'] - 1.5, 5)
    t, tot = start, sum(w)
    for x, k in zip(v['lines'], w):
        x['t'] = round(t, 2)
        t += (end - start) * k / tot
    v['timing'] = 'estimated'

def main():
    args = [a for a in sys.argv[1:] if a != '--review']
    review = '--review' in sys.argv
    src = args[0]
    date = os.path.basename(src)[:-3]  # e.g. 2026-12-20 or 2026-12-05-extra
    tpath = args[1] if len(args) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'timings', date + '.json')
    timings = json.load(open(tpath, encoding='utf-8')) if os.path.exists(tpath) else {}
    videos = parse(open(src, encoding='utf-8').read())
    for v in videos:
        ts = timings.get(v['id'])
        if ts and len(ts) == len(v['lines']):
            for x, t in zip(v['lines'], ts):
                x['t'] = t
            v['timing'] = 'exact'
        else:
            estimate(v)
        g = v.pop('guide', None)
        if g:  # walkthrough sections go into the list at their start time, before the phrases said there
            v['lines'] = sorted(g + v['lines'], key=lambda x: (x['t'], not x.get('guide')))
    here = os.path.dirname(os.path.abspath(__file__))
    data = {'date': date, 'videos': videos}
    hw_dir = os.path.join(os.path.dirname(os.path.abspath(src)), 'homework')
    for key, name in (('homework', date + '-homework.md'), ('answers', date + '-answers.md')):
        f = os.path.join(hw_dir, name)
        if os.path.exists(f):
            data[key] = open(f, encoding='utf-8').read()
    # --review: attach this week's review (story + answers), used on Saturdays
    if review:
        for key, name in (('review', 'review-story.md'), ('reviewAnswers', 'review-answers.md')):
            f = os.path.join(hw_dir, 'review', date + '-' + name)
            if not os.path.exists(f):
                f = os.path.join(hw_dir, 'review', name)
            if os.path.exists(f):
                data[key] = open(f, encoding='utf-8').read()
    out = os.path.join(here, 'data', date + '.json')
    json.dump(data, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    idx_path = os.path.join(here, 'data', 'lessons.json')
    idx = json.load(open(idx_path, encoding='utf-8')) if os.path.exists(idx_path) else []
    idx = sorted(set(idx) | {date}, reverse=True)
    json.dump(idx, open(idx_path, 'w', encoding='utf-8'))
    # dates that have a speaking-practice page (speaking/talks/<date>.json)
    tdir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(src))), 'speaking', 'talks')
    if os.path.isdir(tdir):
        json.dump(sorted(f[:-5] for f in os.listdir(tdir) if f.endswith('.json')), open(os.path.join(here, 'data', 'talks.json'), 'w'))
    print('words', build_words(hw_dir, os.path.join(here, 'data', 'words.json')))
    print(out, sorted(k for k in data if k not in ('date', 'videos')), [(v['id'], len(v['lines']), v['timing']) for v in videos])

def tidy(t):
    """One spelling style on all cards: bet/kaf always dotted, geresh after the vowel mark. Skips Hebrew in parentheses."""
    def fix(p):
        if not re.search('[\u05b0-\u05c7]', p):
            return p  # plain Hebrew
        p = p.replace('\u05bc\u05bc', '\u05bc\u0651')
        p = re.sub(r"([\u05d0-\u05ea])'([\u05b0-\u05bc\u05c1\u05c2\u05c7]+)", r"\1\2'", p)
        return re.sub(r"([\u05d1\u05db])(?![\u05b0-\u05bb\u05c7]*\u05bc)", "\\1\u05bc", p)
    return ''.join(x if x.startswith('(') else ''.join(map(fix, re.split(r'(\s+)', x)))
                   for x in re.split(r'(\([^)]*\))', t))

def build_words(hw_dir, out_path):
    """Collect the new-words lists from every homework file into one list for the flashcards."""
    import glob, hashlib
    seen, words = set(), []
    for f in sorted(glob.glob(os.path.join(hw_dir, '*-homework.md'))):
        date = os.path.basename(f)[:10]
        md = open(f, encoding='utf-8').read()
        m = re.search(r'^## מילים חדשות.*$', md, re.M)
        if not m:
            continue
        sec = md[m.end():]
        nxt = re.search(r'^## ', sec, re.M)
        sec = sec[:nxt.start()] if nxt else sec
        for block in re.split(r'\n\s*\n', sec):
            ls = [l.strip() for l in block.strip().split('\n') if l.strip()]
            if not ls or not ls[0].startswith('**'):
                continue
            bold = lambda l: l.startswith('**') and l.endswith('**')
            w = {'tr': ls[0].strip('*').strip(), 'he': '', 'ex': '', 'exHe': '', 'date': date, 'type': 'word'}
            rest = ls[1:]
            if rest and not bold(rest[0]):
                w['he'] = rest.pop(0)
            if rest and bold(rest[0]):
                w['ex'] = rest.pop(0).strip('*').strip()
            if rest and not bold(rest[0]):
                w['exHe'] = rest.pop(0)
            key = re.sub(r'[\u0591-\u05C7]', '', w['tr'])
            if not w['he'] or key in seen:
                continue
            seen.add(key)
            w['id'] = hashlib.md5(key.encode()).hexdigest()[:10]
            words.append(w)
    # cards added from homework feedback: lessons/progress/extra-cards.json
    extra = os.path.join(os.path.dirname(hw_dir), 'progress', 'extra-cards.json')
    if os.path.exists(extra):
        for c in json.load(open(extra, encoding='utf-8')):
            tr, he = (c.get('ar') or '').strip(), (c.get('he') or '').strip()
            key = re.sub(r'[\u0591-\u05C7]', '', tr)
            if not tr or not he or key in seen:
                continue
            seen.add(key)
            words.append({'tr': tr, 'he': he, 'ex': c.get('example_ar', ''), 'exHe': c.get('example_he', ''),
                          'date': c.get('date', ''), 'type': c.get('type', 'word'),
                          'id': hashlib.md5(key.encode()).hexdigest()[:10]})
    # corrections to existing cards: lessons/progress/card-fixes.json, {id: {tr/he/ex/exHe}}.
    # Applied after the ids are computed, so fixing a card's letters never resets its score.
    fixes = os.path.join(os.path.dirname(hw_dir), 'progress', 'card-fixes.json')
    if os.path.exists(fixes):
        fx = json.load(open(fixes, encoding='utf-8'))
        for w in words:
            w.update({k: v for k, v in fx.get(w['id'], {}).items() if k in ('tr', 'he', 'ex', 'exHe')})
    for w in words:
        w['tr'], w['ex'] = tidy(w['tr']), tidy(w['ex'])
        if w['type'] == 'word' and not (w['ex'] and w['exHe']):
            print('WARNING: word card without an example sentence:', w['id'], w['tr'])
    json.dump(words, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    return len(words)

if __name__ == "__main__":
    main()
