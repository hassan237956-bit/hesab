"""nerkh.py — the market prices of gold, coins and currencies, 20 times a day, for «صورت‌های مالی».

Run by .github/workflows/nerkh.yml.  GitHub's timer is often hours late, so it asks many times a day; a timed run takes the
prices only once for each of the 20 windows (every 45 minutes from 08:00 to 22:15 Tehran).  Reads three public sources, takes for each item the median of the
sources that answered (two: their mean), and writes rates.json:
  { "v": 1, "last": {snapshot + "s": the value of each source}, "hist": [snapshots, oldest first, at most 400] }
  snapshot = { "id": "1405/09/13 12:02", "jd": "1405/09/13", "hm": "12:02", "t": ISO-UTC, "p": {item: rial}, "n": {item: sources}, "f": {item: flag} }
Prices are MARKET prices in rial; the program itself takes a few percent off (the price a dealer pays) — that is its setting, not this file's.
Only public prices are here; nothing about anyone's money.  Standard library only."""
import json, re, sys, os, time, urllib.request, datetime

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'
OUT = sys.argv[1] if len(sys.argv) > 1 else 'rates.json'
ITEMS = ['usd', 'eur', 'usdt', 'g18', 'emami', 'bahar', 'nim', 'rob', 'gerami']
DIG = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور', 'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند']

def get(url, tries=2):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'fa,en;q=0.8'})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception as e:
            last = e; time.sleep(3)
    raise last

def num(s):
    d = re.sub(r'[^0-9]', '', str(s).translate(DIG))
    return int(d) if d else 0

def g2j(gy, gm, gd):
    gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600: jy, gy = 979, gy - 1600
    else: jy, gy = 0, gy - 621
    gy2 = gy + 1 if gm > 2 else gy
    days = 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 - 80 + gd + gdm[gm - 1]
    jy += 33 * (days // 12053); days %= 12053
    jy += 4 * (days // 1461); days %= 1461
    if days > 365: jy += (days - 1) // 365; days = (days - 1) % 365
    if days < 186: jm, jd = 1 + days // 31, 1 + days % 31
    else: jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd

def jser(jy, jm, jd):          # a day number, good for differences of a few days
    return jy * 365 + jy // 4 + ((jm - 1) * 31 if jm <= 7 else 186 + (jm - 7) * 30) + jd

TEHRAN = datetime.timedelta(hours=3, minutes=30)             # Iran has no summer time since 1401
STARTS = tuple(divmod(8 * 60 + 45 * k, 60) for k in range(20))   # Tehran time: 20 readings a day, every 45 minutes from 08:00 (to 22:15)

def window_start(now):
    """the latest start (in UTC) that has been passed"""
    teh = now + TEHRAN
    all_ = [(teh - datetime.timedelta(days=d)).replace(hour=h, minute=m, second=0, microsecond=0) for d in (0, 1) for h, m in STARTS]
    return max(x for x in all_ if x <= teh) - TEHRAN

def taken(path, now):
    """is there already a reading of this window?"""
    try:
        with open(path, encoding='utf-8') as f: t = json.load(f)['last']['t']
        return datetime.datetime.strptime(t, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc) >= window_start(now)
    except Exception:
        return False

now = datetime.datetime.now(datetime.timezone.utc)
if os.environ.get('EVENT') == 'schedule' and taken(OUT, now):    # a push or a hand-started run always reads
    print('this window already has its prices'); sys.exit(0)
teh = now + TEHRAN
JY, JM, JD = g2j(teh.year, teh.month, teh.day)
TODAY = jser(JY, JM, JD)
jdate = '%04d/%02d/%02d' % (JY, JM, JD); hm = teh.strftime('%H:%M')
src = {}; notes = []

# 1) tgju.org — its own price feed (rial)
TG = {'usd': 'price_dollar_rl', 'eur': 'price_eur', 'usdt': 'crypto-tether-irr', 'g18': 'geram18', 'emami': 'sekee', 'bahar': 'sekeb',
      'nim': 'nim', 'rob': 'rob', 'gerami': 'gerami'}
for host in ('call1', 'call2', 'call3', 'call4'):
    try:
        cur = json.loads(get('https://%s.tgju.org/ajax.json' % host, 1)).get('current') or {}
        o = {}
        for k, key in TG.items():
            v = cur.get(key)
            if not isinstance(v, dict): continue
            p = num(v.get('p'))
            ts = str(v.get('ts') or '')
            m = re.match(r'(\d{4})-(\d{2})-(\d{2})', ts)
            if m:
                age = (now.date() - datetime.date(int(m[1]), int(m[2]), int(m[3]))).days
                if age > 3: notes.append('tgju %s old (%s)' % (k, ts)); continue
            if p > 0: o[k] = p
        if o: src['tgju'] = o; break
    except Exception as e:
        notes.append('tgju %s: %s' % (host, e))

# 2) alanchand.com — the live numbers on its first page (toman)
AL = {'usd': 'c.usd', 'eur': 'c.eur', 'usdt': 'x.usdt', 'g18': 'g.18ayar', 'emami': 'g.sekkeh', 'bahar': 'g.bahar', 'nim': 'g.nim',
      'rob': 'g.rob', 'gerami': 'g.sek'}
try:
    s = get('https://alanchand.com/')
    live = {}
    for m in re.finditer(r'data-live="([cgx]\.[a-z0-9_]+)"[^>]*>\s*([^<]+?)\s*<', s):
        live.setdefault(m[1], m[2])
    o = {k: num(live[key]) * 10 for k, key in AL.items() if key in live and num(live[key]) > 0}
    if o: src['alan'] = o
    else: notes.append('alanchand: no prices found')
except Exception as e:
    notes.append('alanchand: %s' % e)

# 3) estjt.ir — the Tehran gold and jewellery union (toman); only gold and coins
ES = {'طلا ۱۸ عیار': 'g18', 'سکه طرح جدید': 'emami', 'سکه طرح قدیم': 'bahar', 'نیم سکه': 'nim', 'ربع سکه': 'rob', 'سکه گرمی': 'gerami'}
try:
    s = get('https://www.estjt.ir/')
    m = re.search(r'آخرین\s*بروزرسانی\s*:\s*([^<]+)<', s)
    ok = True
    if m:
        t = m[1].translate(DIG)
        mm = re.search(r'(\d{1,2})\s+(\S+)\s+(\d{4})', t)
        if mm and mm[2] in MONTHS:
            age = TODAY - jser(int(mm[3]), MONTHS.index(mm[2]) + 1, int(mm[1]))
            if age > 2: ok = False; notes.append('estjt old: ' + m[1].strip())
    if ok:
        o = {}
        for r in re.finditer(r'<td class="name">\s*([^<]+?)\s*</td>\s*<td class="price">\s*([^<]+?)\s*</td>', s):
            k = ES.get(re.sub(r'\s+', ' ', r[1]).strip())
            if k and k not in o and num(r[2]) > 0: o[k] = num(r[2]) * 10
        if o: src['estjt'] = o
        else: notes.append('estjt: no prices found')
except Exception as e:
    notes.append('estjt: %s' % e)

old = {}
try: old = json.load(open(OUT, encoding='utf-8'))
except Exception: old = {}
hist = old.get('hist') if isinstance(old.get('hist'), list) else []
prev = (old.get('last') or {}).get('p') or {}

def median(v):
    v = sorted(v); n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2

P, NS, F, S = {}, {}, {}, {}
for k in ITEMS:
    vals = [(name, o[k]) for name, o in src.items() if o.get(k)]
    S[k] = {name: v for name, v in vals}
    if not vals:
        if prev.get(k): P[k] = prev[k]; NS[k] = 0; F[k] = 'stale'
        continue
    md = median([v for _, v in vals])
    use = [v for _, v in vals if abs(v / md - 1) <= 0.06] if len(vals) >= 3 else [v for _, v in vals]
    if len(vals) == 2 and abs(vals[0][1] / vals[1][1] - 1) > 0.06: F[k] = 'disagree'
    val = int(round(median(use)))
    if prev.get(k) and abs(val / prev[k] - 1) > 0.30:          # a jump of more than 30% between two looks: kept out, the last one stays
        F[k] = 'jump %d' % val; P[k] = prev[k]; NS[k] = 0; continue
    P[k] = val; NS[k] = len(use)

for n in notes: print('note:', n)
print('sources:', {k: len(v) for k, v in src.items()})
if not src:
    print('no source answered — rates.json is left as it was'); sys.exit(0)
snap = {'id': jdate + ' ' + hm, 'jd': jdate, 'hm': hm, 't': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'p': P, 'n': NS}
if F: snap['f'] = F
hist = [h for h in hist if isinstance(h, dict) and h.get('id') != snap['id']] + [snap]
# 20 readings a day: keep every reading of the last 2 days, and of the older days only the last one of each day
_days = []
for _h in hist:
    if _h.get('jd') not in _days: _days.append(_h.get('jd'))
_recent = set(_days[-2:]); _lastof = {}
for _h in hist: _lastof[_h.get('jd')] = _h.get('id')
hist = [_h for _h in hist if _h.get('jd') in _recent or _lastof.get(_h.get('jd')) == _h.get('id')]
hist = hist[-400:]
last = dict(snap); last['s'] = S
json.dump({'v': 1, 'src': {'tgju': 'tgju.org', 'alan': 'alanchand.com', 'estjt': 'estjt.ir'}, 'last': last, 'hist': hist},
          open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
for k in ITEMS:
    print('%-7s %15s  %s %s' % (k, '{:,}'.format(P.get(k, 0)), S.get(k), F.get(k, '')))
