#!/usr/bin/env python3
"""Turn saved Gmail connector results into the data for the Account cleanup page.

  scan   merge saved searches into rows.json and summarise senders
  links  find unsubscribe links in saved full messages, list messages still to fetch
  build  join accounts.json (written by Claude) with the mail data into main.json and mail.json

Everything stays in --work. Full unsubscribe links are never printed, because they hold personal tokens.
"""
import argparse, collections, datetime as D, glob, html, json, os, re, sys
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

CATS = ['Email and identity', 'Social', 'Developer and design', 'AI tools', 'Money', 'Shopping, food and travel',
        'Entertainment and games', 'Learning', 'Jobs', 'Health, home and government']
# Many unrelated senders share these domains, so each full address counts as its own sender.
SHARED = ('substack.com', 'shopifyemail.com', 'beehiiv.com', 'convertkit-mail.com', 'convertkit-mail2.com', 'mailchimpapp.net',
          'gmail.com', 'outlook.com', 'hotmail.com', 'yahoo.com', 'googlegroups.com')
CONSENT = 'You shared some Google Account data with '
TWO = {'co', 'com', 'net', 'org', 'gov', 'ac', 'edu', 'bank', 'gen', 'ltd', 'plc'}


def load(path, default=None):
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    if default is None:
        sys.exit(f'Missing {path}')
    return default


def save(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)


def results(a):
    """Every JSON object in the saved tool results."""
    for p in glob.glob(os.path.join(a.results, '**', '*.txt'), recursive=True) + glob.glob(os.path.join(a.results, '**', '*.json'), recursive=True):
        try:
            t = open(p, encoding='utf-8').read()
            d = json.JSONDecoder().raw_decode(t[t.index('{'):])[0]
        except (ValueError, OSError):
            continue
        if isinstance(d, dict):
            yield d


def host(s):
    return s.split('@')[-1].lower().strip('> ')


def root(h):
    p = h.split('.')
    return '.'.join(p[-3:]) if len(p) > 2 and p[-2] in TWO else '.'.join(p[-2:])


def under(h, d):
    return h == d or h.endswith('.' + d)


def sender_key(s):
    h = host(s)
    return s.lower() if any(under(h, x) for x in SHARED) else h


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')[:50]


def day(a, iso):
    return D.datetime.fromisoformat(iso[:19]).replace(tzinfo=D.timezone.utc).astimezone(ZoneInfo(a.tz)).date()


def label(m):
    return (m.get('addressDisplayNames') or [{}])[0].get('displayName', '')


def scan(a):
    rows = {}
    for d in results(a):
        for th in d.get('threads') or []:
            for m in th.get('messages') or []:
                if m.get('id') and m.get('date') and m.get('sender'):
                    rows[m['id']] = m
    R = [m for m in rows.values() if m['sender'].lower() != a.me.lower() and day(a, m['date']) <= a.today]
    save(os.path.join(a.work, 'rows.json'), R)
    g = collections.defaultdict(list)
    for m in R:
        g[root(host(m['sender']))].append(m)
    print(f'{len(R)} messages, {len(g)} sender domains\n\ndomain | messages | first..last | name | subjects')
    for d, ms in sorted(g.items()):
        ms.sort(key=lambda m: m['date'], reverse=True)
        subs = list(dict.fromkeys(html.unescape(m.get('subject', '')).strip()[:60] for m in ms))
        print(f"{d} | {len(ms)} | {day(a, ms[-1]['date'])}..{day(a, ms[0]['date'])} | {label(ms[0])[:30]} | {' ; '.join(subs[:3])}")
    apps = {}
    for m in R:
        s = html.unescape(m.get('subject', ''))
        if s.startswith(CONSENT):
            apps[s[len(CONSENT):]] = max(apps.get(s[len(CONSENT):], ''), str(day(a, m['date'])))
    print('\nSigned in with Google:', ', '.join(f'{k} ({v})' for k, v in sorted(apps.items())) or 'none found')
    print('\nAdd this to the next search so that each page brings new senders:')
    print('-from:{' + ' '.join(sorted(g)) + '}')


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.a, self.cur, self.tail = [], None, ''

    def handle_starttag(self, tag, attrs):
        at = dict(attrs)
        if tag == 'a':
            self.cur = [at.get('href') or '', '']
            self.a.append((self.cur, self.tail[-90:]))
        if tag == 'img' and self.cur is not None:
            self.cur[1] += ' ' + (at.get('alt') or '')

    def handle_endtag(self, tag):
        if tag == 'a':
            self.cur = None

    def handle_data(self, d):
        if self.cur is not None:
            self.cur[1] += d
        self.tail = (self.tail + ' ' + d)[-200:]


def pick(m):
    """Best unsubscribe link of a message as (score, url), or None. 9 says unsubscribe, 5 is a preferences page."""
    body, c = m.get('htmlBody') or '', []
    p = Links()
    p.feed(body)
    squash = lambda s: re.sub(r'\s+', ' ', s).strip().lower()
    for i, ((u, t), before) in enumerate(p.a):
        u, t, b = html.unescape(u).strip(), squash(t), squash(before)
        if not u.lower().startswith('https://'):
            continue
        if re.search(r'unsub|un-sub|opt[ -]?out|stop receiving', t): s = 9
        elif re.search(r'unsubscri|optout|opt-out|opt_out', u.lower()): s = 8
        elif re.search(r'(unsubscribe|opt[ -]?out|stop receiving|no longer (wish|want))[^.]{0,60}$', b) and len(t) < 40: s = 7
        elif re.search(r'preference|manage|notification|email settings|update your', t) and len(t) < 60: s = 5
        else: continue
        c.append((s, i, u))
    # "click <a>here</a> to unsubscribe"
    for x in re.finditer(r'(?is)<a\b[^>]*?href\s*=\s*["\'](https://[^"\']+)["\'][^>]*>(?:(?!</a>).){0,300}</a>\s*(?:<[^>]+>\s*)*to unsubscribe', body):
        c.append((9, x.start() + 10**7, html.unescape(x.group(1))))
    if not c:
        t = m.get('plaintextBody') or ''
        for x in re.finditer(r'(?i)unsubscribe[^\n]{0,40}\n?\s*[<(\[]?\s*(https://[^\s>)\]]+)|(https://[^\s>)\]]*unsub[^\s>)\]]*)', t):
            c.append((6, x.start(), x.group(1) or x.group(2)))
    if not c:
        return None
    s, _, u = max(c, key=lambda x: x[:2])
    return s, re.sub(r'\s+', '', u)


def links(a):
    R = load(os.path.join(a.work, 'rows.json'))
    since = a.today - D.timedelta(days=a.days)
    out = {}
    for d in results(a):
        if d.get('id') and d.get('sender') and ('htmlBody' in d or 'plaintextBody' in d):
            b = pick(d)
            out[d['id']] = dict(sender=d['sender'].lower(), date=d['date'], subj=html.unescape(d.get('subject', ''))[:110],
                                name=label(d), score=b[0] if b else 0, url=b[1] if b else '')
    save(os.path.join(a.work, 'links.json'), out)
    print(f'{len(out)} full messages read\n\nsender | subject | score | link host')
    for o in sorted(out.values(), key=lambda o: host(o['sender'])):
        where = o['url'].split('/')[2] if o['url'] else 'NO LINK'
        print(f"{o['sender']} | {o['subj'][:50]} | {o['score']} | {where}")
    have, g = {sender_key(o['sender']) for o in out.values()}, collections.defaultdict(list)
    for m in R:
        if day(a, m['date']) >= since:
            g[sender_key(m['sender'])].append(m)
    todo = []
    for k, ms in g.items():
        promo = [m for m in ms if 'CATEGORY_PROMOTIONS' in (m.get('labelIds') or [])]
        if k not in have and (promo or len(ms) > 1):
            m = max(promo or ms, key=lambda m: m['date'])
            todo.append((not promo, k, m['id'], html.unescape(m.get('subject', ''))[:60]))
    print('\nStill to fetch in full (skip any that only send codes, alerts or receipts):')
    for other, k, i, s in sorted(todo):
        print(f"{i} | {k} | {s}{'' if other else ' | promotions'}")


def build(a):
    R, L = load(os.path.join(a.work, 'rows.json')), load(os.path.join(a.work, 'links.json'), {})
    A = load(os.path.join(a.work, 'accounts.json'), [])
    over = {k.lower(): v for k, v in load(os.path.join(a.work, 'senders.json'), {}).items()}
    old = load(os.path.join(a.work, 'previous-main.json'), {}).get('items', [])
    oldm = load(os.path.join(a.work, 'previous-mail.json'), {}).get('items', [])
    year = str(a.today - D.timedelta(days=365))
    H = [(host(m['sender']), html.unescape(m.get('subject', '')), str(day(a, m['date'])), 'CATEGORY_PROMOTIONS' in (m.get('labelIds') or [])) for m in R]
    doms = lambda q: re.findall(r'[\w-]+(?:\.[\w-]+)+', q.split('"')[0]) if q.startswith('from:') and '"' not in q else []

    def newest(ds, app=None):  # marketing mail counts only when there is nothing else
        got = [(not promo, d) for h, s, d, promo in H if any(under(h, x) for x in ds) or (app and s == CONSENT + app)]
        return max(got)[1] if got else ''

    items, bad, woke = {}, [], []
    for x in old:  # refresh: keep every known account, with a newer date where new mail shows one
        d = newest(doms(x.get('mail', '')))
        if d > x.get('date', ''):
            x['date'] = d
        if x['status'] in ('Active', 'Quiet'):
            now = 'Active' if x['date'] >= year else 'Quiet'
            if now != x['status']:
                woke.append(f"{x['name']} {x['status']} to {now}")
            x['status'] = now
        items[x['id']] = x
    names, rank, fresh = collections.Counter(x['name'] for x in A), 0, set()
    for x in A:
        n, ds, app = x['name'], x.get('domains') or [], x.get('google')
        date = x.get('date') or newest(ds, app)
        if x.get('cat') not in CATS: bad.append(f'{n}: unknown category {x.get("cat")!r}')
        if x.get('kind') not in ('account', 'marketing', 'closed'): bad.append(f'{n}: kind must be account, marketing or closed')
        if not date: bad.append(f'{n}: no mail found for {ds or app}, so give a date or fix the domain')
        if not (ds or app or x.get('mail')): bad.append(f'{n}: needs domains, google or mail')
        q = x.get('mail') or (f"from:({' OR '.join(ds)})" if ds else f'from:noreply-accounts@google.com "{app}"')
        st = {'marketing': 'Unclear', 'closed': 'Closed'}.get(x.get('kind')) or ('Active' if date >= year else 'Quiet')
        i = slug(n + (' ' + x.get('user', '') if names[n] > 1 else ''))
        it = dict(id=i, name=n, status=st, cat=x.get('cat'), date=date, ev=x.get('ev', ''), user=x.get('user', ''),
                  via=x.get('via') or ('Google' if app else ''), note=x.get('note', ''), mail=q)
        if x.get('check'):
            it.update(check=True, rank=rank)
            rank += 1
        if i in fresh: bad.append(f'{n}: listed twice')
        fresh.add(i)
        items[i] = it
    if bad:
        sys.exit('Fix accounts.json:\n' + '\n'.join(bad))
    mail = {x['id']: x for x in oldm}
    known = {k: x for x in oldm for k in [x['q'][5:].lower()]}
    for o in sorted(L.values(), key=lambda o: (o['date'], o['score'])):  # newest message wins
        k = sender_key(o['sender'])
        v = over.get(o['sender']) or over.get(k) or {}
        if v.get('skip'):
            continue
        p = known.get(k)
        acc = v.get('account') or next((x['id'] for x in items.values() if any(under(k, d) for d in doms(x['mail']))), '') if '@' not in k else v.get('account', '')
        if acc and acc not in items:
            acc = next((x['id'] for x in items.values() if x['name'] == acc), '') or sys.exit(f"senders.json: no account named {acc!r}")
        full = p['name'] if p else v.get('name') or (items[acc]['name'] if acc else o['name'] or k)
        i = p['id'] if p else 'm-' + slug(full)
        url = '' if v.get('no_link') else o['url']
        if not url and i in mail:
            url = mail[i]['url']
        mail[i] = dict(id=i, name=full if p or v.get('name') else full.split(' (')[0], acc=p['acc'] if p else acc,
                       date=str(day(a, o['date'])), subj=o['subj'], url=url, q='from:' + k)
    save(os.path.join(a.work, 'main.json'), {'items': list(items.values())})
    save(os.path.join(a.work, 'mail.json'), {'items': list(mail.values())})
    M = mail.values()
    print(len(items), 'accounts:', dict(collections.Counter(x['status'] for x in items.values())))
    if woke:
        print('Status changed, so check that the newer mail is about the account and not a newsletter:', ', '.join(woke))
    print('Look at first:', ', '.join(x['name'] for x in sorted(items.values(), key=lambda x: x.get('rank', 999)) if x.get('check')) or 'none')
    print(len(M), 'senders,', sum(bool(x['url']) for x in M), 'with a link. No link:', ', '.join(x['name'] for x in M if not x['url']) or 'none')
    print('Preferences page only:', ', '.join(sorted({o['name'] or o['sender'] for o in L.values() if o['score'] == 5})) or 'none')
    print('Senders not in the account list:', ', '.join(x['name'] for x in M if not x['acc']) or 'none')
    listed = {d for x in items.values() for d in doms(x['mail'])}
    miss = sorted({root(h) for h, *_ in H if not any(under(h, d) for d in listed)})
    print(f'{len(miss)} sender domains in no account (people, newsletters or missed accounts):', ', '.join(miss))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cmd', choices=['scan', 'links', 'build'])
    p.add_argument('--work', required=True, help='private working folder')
    p.add_argument('--results', default='/tmp/claude-tool-results', help='folder holding the saved Gmail results')
    p.add_argument('--me', default='', help="the user's own address, left out of the senders")
    p.add_argument('--tz', default='UTC', help='IANA time zone, such as Asia/Kolkata')
    p.add_argument('--today', type=D.date.fromisoformat, default=None, help='YYYY-MM-DD, default today')
    p.add_argument('--days', type=int, default=365, help='links: how far back a newsletter counts as current')
    a = p.parse_args()
    a.today = a.today or D.datetime.now(ZoneInfo(a.tz)).date()
    os.makedirs(a.work, exist_ok=True)
    {'scan': scan, 'links': links, 'build': build}[a.cmd](a)


if __name__ == '__main__':
    try:
        main()
    except BrokenPipeError:
        sys.stderr.close()
