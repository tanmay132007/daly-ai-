"""Bounded Gemini editorial agent, public evidence collectors, durable delivery journal."""
import argparse
import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
UTC = timezone.utc
IST = ZoneInfo('Asia/Kolkata')
FEEDS = {
    'TechCrunch': 'https://techcrunch.com/feed/',
    'The Verge': 'https://www.theverge.com/rss/index.xml',
    'MIT Technology Review': 'https://www.technologyreview.com/feed/',
    'Hugging Face': 'https://huggingface.co/blog/feed.xml',
    'Google AI': 'https://blog.google/technology/ai/rss/',
    'OpenAI': 'https://openai.com/news/rss.xml',
    'DeepMind': 'https://deepmind.google/blog/rss.xml',
    'Product Hunt': 'https://www.producthunt.com/feed',
    'arXiv cs.AI': 'https://rss.arxiv.org/rss/cs.AI',
}
RELEASE_REPOS = ['ollama/ollama', 'huggingface/transformers', 'langchain-ai/langgraph']


def clean(value, limit=600):
    return re.sub(r'\s+', ' ', BeautifulSoup(str(value or ''), 'html.parser').get_text(' ')).strip()[:limit]


def canonical(url):
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.netloc or p.username:
        raise ValueError('unsafe source URL')
    # Preserve meaningful query strings; drop only known tracking parameters.
    from urllib.parse import parse_qsl, urlencode
    q = urlencode([(k, v) for k, v in parse_qsl(p.query) if not k.startswith('utm_')])
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip('/'), q, ''))


def stamp(value):
    if not value:
        return None
    try:
        d = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)
    except ValueError:
        return None


def request(method, url, *, attempts=3, **kwargs):
    """Never log URL/response bodies: messaging credentials can be in URLs."""
    headers = {'User-Agent': 'personal-daily-ai-brief/1.0'}
    headers.update(kwargs.pop('headers', {}))
    for i in range(attempts):
        try:
            r = requests.request(method, url, timeout=(10, 45), headers=headers, **kwargs)
            if r.status_code == 429 or r.status_code >= 500:
                if i + 1 < attempts:
                    delay = r.headers.get('Retry-After', '')
                    time.sleep(min(60, int(delay)) if delay.isdigit() else 5 * 2 ** i)
                    continue
            if not r.ok:
                raise RuntimeError(f'HTTP {r.status_code}')
            return r
        except requests.RequestException:
            if i + 1 == attempts:
                raise RuntimeError('network request failed') from None
            time.sleep(5 * 2 ** i)
    raise RuntimeError('retry budget exhausted')


def gh(path, params=None):
    token = os.getenv('GH_TOKEN', '')
    return request('GET', 'https://api.github.com/' + path,
                   headers={'Authorization': f'Bearer {token}'} if token else {}, params=params).json()


def collect(now):
    import feedparser
    start = now - timedelta(hours=24)
    items, warnings, seen = [], [], set()

    def add(source, title, url, body, date, kind='news'):
        if date is None or not start <= date <= now:
            return
        try:
            url = canonical(url)
        except (ValueError, TypeError):
            return
        if url in seen:
            return
        seen.add(url)
        items.append(dict(id=hashlib.sha256(url.encode()).hexdigest()[:16], source=source,
                          title=clean(title, 140), url=url, text=clean(body, 450),
                          published=date.isoformat(), kind=kind))

    for name, url in FEEDS.items():
        try:
            feed = feedparser.parse(request('GET', url).content)
            if not feed.entries:
                raise ValueError('empty feed')
            for e in feed.entries[:40]:
                # Missing publication dates are excluded; updates do not prove a release.
                dt = e.get('published_parsed')
                date = datetime(*dt[:6], tzinfo=UTC) if dt else None
                add(name, e.get('title'), e.get('link'), e.get('summary'), date,
                    'insight' if name.startswith('arXiv') else 'news')
        except Exception:
            warnings.append(name)
    # Anthropic has no assumed official RSS: parse dated news cards, fail visibly.
    try:
        soup = BeautifulSoup(request('GET', 'https://www.anthropic.com/news').text, 'html.parser')
        count = 0
        for a in soup.select('a[href^="/news/"]'):
            t = a.find('time')
            if t:
                date = stamp(t.get('datetime'))
                add('Anthropic', a.get_text(' ', strip=True), 'https://www.anthropic.com' + a['href'],
                    a.get_text(' ', strip=True), date)
                count += 1
        if not count:
            warnings.append('Anthropic (no parseable dated cards)')
    except Exception:
        warnings.append('Anthropic')
    for tag in ['front_page', 'show_hn']:
        try:
            data = request('GET', 'https://hn.algolia.com/api/v1/search', params={
                'tags': tag, 'numericFilters': f'created_at_i>{int(start.timestamp())}',
                'hitsPerPage': 25}).json()
            for e in data['hits']:
                add('HN ' + tag, e['title'], e.get('url') or 'https://news.ycombinator.com/item?id=' + e['objectID'],
                    e.get('story_text') or e['title'], stamp(e['created_at']), 'release' if tag == 'show_hn' else 'news')
        except Exception:
            warnings.append('HN ' + tag)
    try:
        models = request('GET', 'https://huggingface.co/api/models', params={
            'sort': 'trendingScore', 'limit': 15, 'full': 'true'}).json()
        for e in models:
            add('HF trending models', e['id'], 'https://huggingface.co/' + e['id'],
                'New model listing. Task: ' + str(e.get('pipeline_tag', 'unspecified')),
                stamp(e.get('createdAt')), 'release')
    except Exception:
        warnings.append('HF models')
    try:
        for e in request('GET', 'https://huggingface.co/api/daily_papers').json()[:20]:
            p = e['paper']
            add('HF papers', p['title'], 'https://huggingface.co/papers/' + p['id'],
                p.get('summary'), stamp(p.get('publishedAt')), 'insight')
    except Exception:
        warnings.append('HF papers')
    for repo in RELEASE_REPOS:
        try:
            for e in gh(f'repos/{repo}/releases', {'per_page': 3}):
                if not e.get('draft'):
                    add('GitHub release', repo + ': ' + str(e.get('name') or e['tag_name']),
                        e['html_url'], e.get('body'), stamp(e.get('published_at')), 'release')
        except Exception:
            warnings.append('release:' + repo)
    # Round-robin source cap prevents prolific publishers consuming the prompt.
    buckets = {}
    for e in sorted(items, key=lambda x: x['published'], reverse=True):
        buckets.setdefault(e['source'], []).append(e)
    balanced = []
    for i in range(8):
        for bucket in buckets.values():
            if i < len(bucket) and len(balanced) < 65:
                balanced.append(bucket[i])
    return balanced, warnings


def repositories(now):
    repos = []
    try:
        soup = BeautifulSoup(request('GET', 'https://github.com/trending?since=daily').text, 'html.parser')
        for row in soup.select('article.Box-row')[:10]:
            a = row.select_one('h2 a')
            name = a['href'].strip('/')
            star = row.select_one('a[href$="/stargazers"]')
            lang = row.select_one('[itemprop="programmingLanguage"]')
            daily = row.find(string=re.compile(r'stars today'))
            repos.append(dict(id=name, url='https://github.com/' + name,
                              description=clean(row.select_one('p').get_text() if row.select_one('p') else '', 300),
                              stars=clean(star.get_text(), 30) if star else 'unknown',
                              language=clean(lang.get_text(), 30) if lang else 'unspecified',
                              evidence=clean(daily, 50) if daily else 'Listed on GitHub Trending today'))
        if len(repos) != 10:
            raise ValueError('trending structure changed')
        return repos, 'GitHub Trending daily', []
    except Exception:
        try:
            cutoff = (now - timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%SZ')
            data = gh('search/repositories', {'q': f'pushed:>={cutoff} archived:false fork:false',
                                             'sort': 'stars', 'order': 'desc', 'per_page': 10})
            repos = [dict(id=e['full_name'], url=e['html_url'], description=clean(e['description'], 300),
                          stars=e['stargazers_count'], language=e['language'] or 'unspecified',
                          evidence='Recently pushed; ranked by total stars, not daily growth') for e in data['items']]
            return repos, 'Popular recently pushed repos (fallback; not a trend ranking)', ['GitHub Trending']
        except Exception:
            return [], 'Repositories unavailable', ['GitHub Trending and Search']


def safe_text(value, limit):
    if not isinstance(value, str) or len(value) > limit or re.search(r'https?://|www\.', value, re.I):
        raise ValueError('invalid agent text')
    return value.replace('*', '').replace('_', '').strip()


def validate(data, items, repos, history):
    ids = {i['id'] for i in items}
    used = set()
    for key, cap in [('news', 7), ('releases', 4)]:
        if not isinstance(data.get(key), list) or len(data[key]) > cap:
            raise ValueError('invalid selection')
        for e in data[key]:
            if e['id'] not in ids or e['id'] in used:
                raise ValueError('unknown or duplicate source')
            used.add(e['id'])
            e['headline'] = safe_text(e['headline'], 65)
            e['summary'] = safe_text(e['summary'], 130)
    if [e['id'] for e in data['repos']] != [e['id'] for e in repos]:
        raise ValueError('repo list changed')
    for e in data['repos']:
        e['summary'] = safe_text(e['summary'], 100)
    ins = data.get('insight')
    if ins:
        if ins['id'] not in ids:
            raise ValueError('unknown insight')
        ins['topic'] = safe_text(ins['topic'], 70).lower()
        ins['explanation'] = safe_text(ins['explanation'], 350)
        if len(ins['explanation'].splitlines()) > 6:
            raise ValueError('insight too long')
        if any(h['id'] == ins['id'] or h['topic'] == ins['topic'] for h in history):
            data['insight'] = None
    data['tip'] = safe_text(data.get('tip', ''), 120) if data.get('insight') else ''
    return data


class GeminiEditorialAgent:
    """A bounded editorial agent step; no paid tools or hidden agent loops."""
    def run(self, items, repos, history):
        model = os.getenv('GEMINI_MODEL', 'gemini-3.1-flash-lite')
        if not re.fullmatch(r'[a-zA-Z0-9.-]+', model):
            raise ValueError('invalid model')
        payload = dict(items=items, repositories=repos, history=history)
        body = {'systemInstruction': {'parts': [{'text': (ROOT / 'system_prompt.txt').read_text()}]},
                'contents': [{'role': 'user', 'parts': [{'text': json.dumps(payload)}]}],
                'generationConfig': {'temperature': 0.2, 'maxOutputTokens': 6500,
                                     'responseMimeType': 'application/json'}}
        # Maximum two model requests including network/429 retries and JSON repairs.
        for attempt in range(2):
            try:
                result = request('POST', f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                                 attempts=1, headers={'x-goog-api-key': os.environ['GEMINI_API_KEY']}, json=body).json()
                text = ''.join(p.get('text', '') for p in result['candidates'][0]['content']['parts'] if not p.get('thought'))
                return validate(json.loads(text), items, repos, history)
            except Exception:
                if attempt:
                    raise RuntimeError('Gemini agent failed after two attempts') from None
                time.sleep(60)
        raise RuntimeError('agent failed')


def render(data, items, repos, label, now, warnings):
    lookup = {e['id']: e for e in items}
    head = '📰 *DAILY AI & TECH BRIEF* | ' + now.astimezone(IST).strftime('%d %b %Y')
    blocks = [head, '🔥 *TOP NEWS (Last 24h)*']
    for i, e in enumerate(data['news'], 1):
        blocks.append(f"{i}. *{e['headline']}*: {e['summary']}\n🔗 {lookup[e['id']]['url']}")
    if not data['news']:
        blocks.append('No major news in fetched sources.')
    blocks.append('🚀 *NEW RELEASES TODAY*')
    for e in data['releases']:
        blocks.append(f"• *{e['headline']}*: {e['summary']}\n🔗 {lookup[e['id']]['url']}")
    if not data['releases']:
        blocks.append('No confirmed new releases in fetched sources.')
    blocks.append('⭐ *TOP 10 GITHUB REPOS*\n' + label)
    for i, (e, summary) in enumerate(zip(repos, data['repos']), 1):
        blocks.append(f"{i}. *{e['id']}* | ⭐ {e['stars']} | {e['language']}\n{summary['summary']}\n{e['evidence']}\n🔗 {e['url']}")
    if not repos:
        blocks.append('Repository sources unavailable today.')
    ins = data.get('insight')
    blocks.append('🧠 *AI INSIGHT OF THE DAY*\n' + (
        ins['explanation'] + '\n🔗 ' + lookup[ins['id']]['url'] if ins else 'No fresh, non-repeated insight available today.'))
    if ins:
        blocks.append('💡 *Try today:* ' + data['tip'])
    if warnings:
        blocks.append('⚠️ Partial coverage: ' + ', '.join(warnings))
    messages, current = [], ''
    for b in blocks:
        if len(b) > 3300:
            raise ValueError('single block too long')
        if len(current) + len(b) + 2 > 3300:
            messages.append(current)
            current = ''
        current += ('\n\n' if current else '') + b
    if current:
        messages.append(current)
    if len(messages) > 3:
        raise ValueError('digest exceeds three messages; refusing to truncate sources')
    return [f'[{i}/{len(messages)}] {m}' for i, m in enumerate(messages, 1)]


def send(channel, text):
    if channel == 'whatsapp':
        r = request('GET', 'https://api.callmebot.com/whatsapp.php', attempts=1, params={
            'phone': os.environ['CALLMEBOT_PHONE'], 'apikey': os.environ['CALLMEBOT_API_KEY'], 'text': text})
        # HTTP 200 alone can still be an error page. This is queue acceptance, not a delivery receipt.
        response = BeautifulSoup(r.text, 'html.parser').get_text(' ').lower()
        if 'error' in response or not re.search(r'message.*(queued|sent)|success', response, re.S):
            raise RuntimeError('CallMeBot did not confirm acceptance')
    else:
        r = request('POST', 'https://api.telegram.org/bot' + os.environ['TELEGRAM_BOT_TOKEN'] + '/sendMessage',
                    attempts=1, json={'chat_id': os.environ['TELEGRAM_CHAT_ID'], 'text': text,
                                      'link_preview_options': {'is_disabled': True}}).json()
        if not r.get('ok'):
            raise RuntimeError('Telegram rejected message')


def save(state):
    path = ROOT / 'state/history.json'
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    tmp.replace(path)


def deliver(run, state):
    # Persist each accepted part. A lost HTTP response can still produce duplicates.
    primary = os.getenv('DELIVERY', 'whatsapp')
    if primary not in ('whatsapp', 'telegram'):
        raise ValueError('invalid DELIVERY')
    channel = run.setdefault('channel', primary)
    for i, message in enumerate(run['messages']):
        key = f'{channel}:{i}'
        if key in run['accepted']:
            continue
        try:
            send(channel, message)
        except Exception:
            if channel != 'whatsapp' or not os.getenv('TELEGRAM_BOT_TOKEN'):
                raise
            # Send full digest on fallback, even if WhatsApp accepted earlier parts.
            run['channel'] = 'telegram'
            save(state)
            return deliver(run, state)
        run['accepted'].append(key)
        save(state)
        time.sleep(4)
    run['done'] = True
    if run.get('insight'):
        state['insights'].append(run['insight'])
        state['insights'] = state['insights'][-365:]
    save(state)


def alert():
    text = '⚠️ Daily AI brief failed. Open GitHub → Actions → Daily AI brief for the failed step. No secrets are included in logs.'
    for channel in ('telegram', 'whatsapp'):
        try:
            send(channel, text)
            return
        except Exception:
            pass
    print('ALERT_UNDELIVERABLE: check GitHub Actions failure notifications')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--fetch-only', action='store_true')
    parser.add_argument('--alert-only', action='store_true')
    args = parser.parse_args()
    if args.alert_only:
        alert()
        return
    now = datetime.now(UTC)
    state = json.loads((ROOT / 'state/history.json').read_text())
    day = now.astimezone(IST).date().isoformat()
    existing = state['runs'].get(day)
    if existing and not (args.dry_run or args.fetch_only):
        if not existing.get('done'):
            deliver(existing, state)
        print('Run already completed or resumed; no regeneration')
        return
    items, warnings = collect(now)
    repos, label, repo_warnings = repositories(now)
    warnings += repo_warnings
    out = ROOT / 'out'
    out.mkdir(exist_ok=True)
    (out / 'sources.json').write_text(json.dumps({'items': items, 'repos': repos, 'warnings': warnings}, indent=2))
    print(json.dumps({'fresh_items': len(items), 'repos': len(repos), 'unavailable': warnings}))
    if args.fetch_only:
        return
    if not items and not repos:
        raise RuntimeError('all usable evidence unavailable')
    data = GeminiEditorialAgent().run(items, repos, state['insights'])
    messages = render(data, items, repos, label, now, warnings)
    (out / 'digest.txt').write_text('\n\n--- NEXT MESSAGE ---\n\n'.join(messages))
    if args.dry_run:
        print('Dry run saved to out/digest.txt; no delivery or history changes')
        return
    state['runs'] = {k: v for k, v in state['runs'].items() if k >= (now.astimezone(IST).date() - timedelta(days=7)).isoformat()}
    ins = data.get('insight')
    run = {'messages': messages, 'accepted': [], 'done': False,
           'insight': {'id': ins['id'], 'topic': ins['topic'], 'date': day} if ins else None}
    state['runs'][day] = run
    save(state)
    deliver(run, state)
    print('Digest accepted by ' + run['channel'] + '; end-device delivery not independently verified')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('FAILED: ' + type(e).__name__ + ' (details suppressed to protect credentials)')
        raise SystemExit(1)
