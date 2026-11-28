"""Re-run the checks from the files in this repository alone.  Run: python3 scripts/check_repo.py
1. the post with references, with the [n] markers taken out, is the post as sent (less its one old marker "[58]")
2. every marker has a reference and every reference is cited
3. every quotation of post/quote_check.tsv is in the saved text of the reference it is cited to
4. every line of post/support_check.tsv is in the saved text of its reference
5. every row of the figure's data sums to its total
6. the numbers the figure's two pages draw (figure/nvidia_revenue_by_region.html, docs/index.html) are the rows of the figure's data file
7. the figures of every reported quarter of that file stand side by side in the saved text of the filing the row names
8. every quarter got by subtraction (figure/derived_quarters.tsv), added back to what it was taken from, gives the period's figures, and
   those stand side by side in the saved text of the filing the row names
9. the as-filed figures of data/nvidia_geo_revenue.csv stand side by side in the saved text of the filing each row gives
Controls must fail, or the script stops: words that are in no source (3, 4), and a figure raised by one (6 to 9)."""
import csv, html, re, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]

def norm(t):
    for a, b in (('ﬁ', 'fi'), ('ﬂ', 'fl'), ('ﬀ', 'ff'), ('ﬃ', 'ffi'), ('ﬄ', 'ffl'), ('’', "'"), ('‘', "'"),
                 ('ʼ', "'"), ('“', '"'), ('”', '"'), (' ', ' '), ('–', '-'), ('—', '-'), ('­', '')):
        t = t.replace(a, b)
    return re.sub(r'\s+', ' ', t)

def bare(t): return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 ]+', ' ', norm(t).lower())).strip()

def rows(name): return list(csv.DictReader(open(R / 'post' / name, encoding='utf-8'), delimiter='\t'))

refs = {int(r['number']): r for r in rows('references.tsv')}
_t = {}
def text(n):
    if n in _t: return _t[n]
    t = ''
    for i in refs[n]['saved_ids'].split():
        if i.startswith('fox-smf'):
            t += ' ' + re.sub(r' ?\[speech model[^\]]*\]', '', norm((R / 'transcript/bessent_fox_20261115_passage.md').read_text(encoding='utf-8')))
            continue
        for d in R.glob(f'sources/*/{i}'):
            for name in ('text.txt', 'text.article.txt'):
                if (d / name).exists(): t += ' ' + (d / name).read_text(encoding='utf-8', errors='replace')
            if len(t.strip()) < 2000:      # a page whose words sit in the saved original, not in the extracted text
                for b in d.glob('body.htm*'):
                    raw = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', b.read_text(encoding='utf-8', errors='replace'), flags=re.S)
                    t += ' ' + html.unescape(re.sub(r'<[^>]+>', ' ', raw))
    _t[n] = norm(t); return _t[n]

def has(n, words, loose=False):
    return (bare(words) in bare(text(n))) if loose else (norm(words).lower() in text(n).lower())

bad = []
full = (R / 'post/POST_with_references.txt').read_text(encoding='utf-8')
body = full.split('\n\n\nReferences\n', 1)[0] + '\n'
orig = (R / 'post/POST_original.txt').read_text(encoding='utf-8')
if re.sub(r' \[\d+(?:,\d+)*\]', '', body) != orig.replace(' [58]', ''): bad.append('1: the text was changed')
cited = {int(x) for m in re.finditer(r' \[(\d+(?:,\d+)*)\]', body) for x in m.group(1).split(',')}
listed = {int(m.group(1)) for m in re.finditer(r'^\[(\d+)\] ', full.split('\n\n\nReferences\n', 1)[1], flags=re.M)}
if cited != listed or cited != set(refs): bad.append(f'2: markers and references do not match: {sorted(cited ^ listed)}')
nq = absent = 0
for r in rows('quote_check.tsv'):
    if r['result'].startswith('his own words'): continue
    nums = [int(x) for x in re.findall(r'\[(\d+)\]', r['result'])]
    q = re.sub(r' \[sic\]$', '', norm(r['quotation'])).rstrip('.').strip()
    parts = [p.strip(' .') for p in re.split(r'\.\.\.', q) if len(p.strip(' .')) > 8]
    if r['result'].startswith('WORDS DIFFER'):
        print('   noted, not checked:', r['result'], '|', r['quotation'][:70]); continue
    loose = 'punctuation' in r['result']
    held = [n for n in nums if refs[n]['saved_ids'] and text(n).strip()]
    if not held: absent += 1; continue
    nq += 1
    if not any(all(has(n, p, loose) for p in parts) for n in held): bad.append('3: quotation not found: ' + r['quotation'][:80])
ns = 0
for r in rows('support_check.tsv'):
    if not text(int(r['reference'])).strip(): absent += 1; continue
    ns += 1
    if not has(int(r['reference']), r['words_of_the_source']): bad.append('4: words not found: ' + r['words_of_the_source'][:80])
if has(min(n for n in refs if refs[n]['saved_ids'] and 'fox' not in refs[n]['saved_ids'] and text(n).strip()), 'these words are in no source at all, by design'): bad.append('control: the check cannot fail')
for r in csv.DictReader(open(R / 'figure/nvidia_region_quarterly_both_bases.csv', encoding='utf-8')):
    s = sum(int(r[k]) for k in ('united_states', 'singapore', 'taiwan', 'china_incl_hong_kong', 'other') if r[k] not in ('', 'NA', 'None'))
    if s != int(r['total']): bad.append('5: a figure row does not sum: ' + r['quarter_ended'])

# ---- the figure: what its pages draw, its data file, and the filings
K = (('us', 'united_states'), ('sg', 'singapore'), ('tw', 'taiwan'), ('cn', 'china_incl_hong_kong'), ('ot', 'other'), ('t', 'total'))
fig = list(csv.DictReader(open(R / 'figure/nvidia_region_quarterly_both_bases.csv', encoding='utf-8')))
by = {(r['quarter_ended'], r['basis']): r for r in fig}
filed = sorted((r['quarter_ended'], r['basis']) + tuple(r[c] for _, c in K) + (r['derived'],) for r in fig)

def drawn(page):
    """the rows the page's own script draws: quarter, basis, the amounts, and whether the quarter was got by subtraction"""
    out = []
    for name, basis in (('BILLING', 'billing'), ('HQ', 'headquarters')):
        a = page.index('var ' + name + ' = ['); b = page.index('];', a)
        for m in re.finditer(r'\{([^{}]*)\}', page[a:b]):
            f = dict(re.findall(r'(\w+): ("[^"]*"|\d+)', m.group(1)))
            out.append((f['q'].strip('"'), basis) + tuple(f.get(k, '') for k, _ in K) + ('yes' if f.get('d') == '1' else 'no',))
    return sorted(out)

for name in ('figure/nvidia_revenue_by_region.html', 'docs/index.html'):
    page = (R / name).read_text(encoding='utf-8')
    got = drawn(page)
    if got != filed: bad.append(f'6: {name} draws other numbers than the data file: {sorted(set(got) ^ set(filed))[:2]}')
    twin = re.sub(r'(var BILLING = \[\s*\{ q: "[^"]+", us: )(\d+)', lambda m: m.group(1) + str(int(m.group(2)) + 1), page, count=1)
    if twin == page or drawn(twin) == filed: bad.append('control: check 6 cannot fail on ' + name)

_f = {}
def filing(i):
    if i not in _f:
        t = ''
        for d in R.glob('sources/*/' + i):
            for name in ('text.txt', 'text.article.txt'):
                if (d / name).exists(): t += ' ' + (d / name).read_text(encoding='utf-8', errors='replace')
        _f[i] = re.sub(r'\s+', ' ', t)
    return _f[i]

def together(i, nums, span=400):
    """True when every amount is printed in the filing's saved text within `span` characters of one printing of the first"""
    t = filing(i)
    at = [[m.start() for m in re.finditer(r'(?<![\d,.])' + re.escape(format(n, ',')) + r'(?![\d,]|\.\d)', t)] for n in nums]
    return bool(nums) and any(all(any(abs(b - a) <= span for b in o) for o in at[1:]) for a in at[0])

def amounts(r, pre=''): return [int(r[pre + c]) for _, c in K if r.get(pre + c) not in ('', 'NA', 'None', None)]
def named(r): return re.findall(r'\b((?:ms|man)-[a-z0-9-]+)', r['source'])
def one_more(nums): return [nums[0] + 1] + nums[1:]

nf = 0
for r in fig:
    if r['derived'] == 'yes': continue
    nf += 1
    if not named(r) or not together(named(r)[0], amounts(r)): bad.append('7: figures not found side by side in the filing named: ' + r['quarter_ended'] + ' ' + r['basis'])
r = next(x for x in fig if x['derived'] != 'yes')
if together(named(r)[0], one_more(amounts(r))): bad.append('control: check 7 cannot fail')

der = list(csv.DictReader(open(R / 'figure/derived_quarters.tsv', encoding='utf-8'), delimiter='\t'))
if sorted((d['quarter_ended'], d['basis']) for d in der) != sorted(k for k, r in by.items() if r['derived'] == 'yes'):
    bad.append('8: figure/derived_quarters.tsv does not list the quarters the data file marks as got by subtraction')
nd = 0
for d in der:
    where = d['quarter_ended'] + ' ' + d['basis']
    r = by.get((d['quarter_ended'], d['basis']))
    if r is None: continue
    nd += 1
    add = [amounts(by[(q, d['basis'])]) for q in d['quarters_added_back'].split()]
    part = amounts(d, 'part_')
    if part:
        add.append(part)
        if not together(d['part_period_in'], part): bad.append('8: the part-period figures are not found side by side in ' + d['part_period_in'] + ': ' + where)
    s = amounts(r)
    if any(len(a) != len(s) for a in add): bad.append('8: figures of different shape added: ' + where); continue
    for a in add: s = [x + y for x, y in zip(s, a)]
    if s != amounts(d, 'period_'): bad.append('8: adding back does not give the period figures listed: ' + where)
    if d['period_figures_in'] not in r['source']: bad.append('8: the data file names another filing: ' + where)
    if not together(d['period_figures_in'], s): bad.append('8: the period figures are not found side by side in ' + d['period_figures_in'] + ': ' + where)
if not der or together(der[0]['period_figures_in'], one_more(amounts(der[0], 'period_'))): bad.append('control: check 8 cannot fail')

copies = {}                      # a filing's accession number -> the folders that hold a saved copy of it
for m in sorted(R.glob('sources/documents/*/meta.json')):
    a = re.search(r'/(\d{18})/', m.read_text(encoding='utf-8'))
    if a: copies.setdefault(a.group(1), []).append(m.parent.name)
groups = {}
for r in csv.DictReader(open(R / 'data/nvidia_geo_revenue.csv', encoding='utf-8')):
    groups.setdefault((r['period'], r['basis'], re.search(r'/(\d{18})/', r['filing_url']).group(1)), []).append(int(r['usd_millions']))
ng = 0
for (period, basis, acc), nums in sorted(groups.items()):
    ng += len(nums)
    if not any(together(i, nums) for i in copies.get(acc, [])): bad.append('9: as-filed figures not found side by side in their filing: ' + period + ' ' + basis)
(period, basis, acc), nums = sorted(groups.items())[0]
if any(together(i, one_more(nums)) for i in copies.get(acc, [])): bad.append('control: check 9 cannot fail')

print(f'markers {len(cited)} numbers, references {len(refs)}, quotations checked {nq}, supporting lines checked {ns}, not held in this copy {absent}')
print(f'figure: {len(filed)} rows compared with 2 pages; {nf} reported quarters and {nd} quarters got by subtraction looked up in their filings; as-filed figures looked up {ng}')
if bad:
    print('FAILED'); print('\n'.join(bad)); sys.exit(1)
print('all checks pass')
