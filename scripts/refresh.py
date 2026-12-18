"""Refresh the public tracker and OPC headline index without accessing leaked data."""
import argparse
import csv
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
from http.client import HTTPException
import io
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('organization_incident', 'disclosed', 'sector', 'province_or_territory',
          'users_affected', 'cause', 'status', 'summary', 'sources', 'url', 'record_updated')
ID = re.compile(r'https://cybersecuritynews\.ca/breaches/([a-z0-9-]+)')
TIMESTAMP = '%Y-%m-%dT%H:%M:%SZ'


def require(test, reason):
    if not test:
        raise ValueError(reason)


def download(url, cfg):
    """Only visit the configured publishers. Never follow citations from the CSV."""
    require(urlsplit(url).scheme == 'https', 'HTTPS input required')
    req = Request(url, headers={'User-Agent': 'CoolCode.ca/BreachLedger (+https://coolcode.ca/breachledger/)',
                                'Accept-Encoding': 'identity'})
    for attempt in range(2):
        try:
            with urlopen(req, timeout=cfg['timeoutSeconds']) as response:
                require(response.status == 200 and response.geturl() == url
                        and not response.headers.get('Content-Range'), 'Partial or redirected download')
                body = response.read(cfg['maxBytes'] + 1)
                require(0 < len(body) <= cfg['maxBytes'], 'Download size outside limits')
                lengths = response.headers.get_all('Content-Length', [])
                require(all(int(n) == len(body) for n in lengths), 'Transfer length mismatch')
                return body
        except (TimeoutError, URLError, ConnectionError) as exc:
            if attempt or (isinstance(exc, HTTPError) and exc.code not in {502, 503, 504}):
                raise
            time.sleep(2)


def public_text(value):
    require(isinstance(value, str) and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', value),
            'Unexpected control character')
    text = ' '.join(value.split())
    require(text and len(text) <= 6000 and not re.search(r'\S+@\S+\.\w+', text),
            'Empty, oversized or email-bearing text needs review')
    return text


def source_link(link):
    require(isinstance(link, str) and link.isascii() and not re.search(r'[\x00-\x20\\\x7f]', link),
            'Invalid citation')
    parts = urlsplit(link)
    require(parts.scheme in {'https', 'http'} and
            re.fullmatch(r'(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}', parts.netloc),
            'Invalid citation host or scheme')
    return parts.scheme == 'https'


def validate_record(row, today):
    require(set(row) == set(FIELDS) | {'id'}, 'Missing or unexpected field')
    match = ID.fullmatch(row['url'])
    require(match and match[1] == row['id'], 'Invalid tracker permalink')
    for field in ('organization_incident', 'sector', 'province_or_territory', 'cause', 'status', 'summary'):
        require(public_text(row[field]) == row[field], 'Non-normalized field')
    for key in ('disclosed', 'record_updated'):
        require(date.fromisoformat(row[key]).isoformat() == row[key], 'Invalid date')
    require('1900-01-01' <= row['disclosed'] <= row['record_updated'] <= today, 'Inconsistent dates')
    n = row['users_affected']
    require(n is None or (type(n) is int and 0 <= n < 2**53), 'Invalid affected count')
    links = row['sources']
    require(isinstance(links, list) and all(source_link(link) for link in links)
            and len(links) == len(set(links)), 'Invalid published citation')


def parse_csv(raw, today):
    reader = csv.reader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
    header = next(reader, [])
    require(sorted(header) == sorted(FIELDS), 'CSV schema changed')
    records, seen = [], set()
    for fields in reader:
        require(len(fields) == len(header), f'Bad column count at CSV line {reader.line_num}')
        row = dict(zip(header, fields))
        row['id'] = row['url'].rsplit('/', 1)[-1]
        require(row['id'] not in seen, 'Duplicate tracker ID')
        seen.add(row['id'])
        count = row['users_affected']
        require(not count or re.fullmatch('[0-9]+', count), 'Malformed affected count')
        row['users_affected'] = int(count) if count else None
        row['cause'] = row['cause'] or 'Not disclosed'
        for key in ('summary', 'organization_incident', 'cause', 'sector', 'status', 'province_or_territory'):
            row[key] = public_text(row[key])
        links = row['sources'].split()
        require(links, 'Missing citations')
        # Keep the tracker permalink, including for old entries with HTTP-only sources.
        row['sources'] = sorted({url for url in links if source_link(url)})
        validate_record(row, today)
        records.append(row)
    require(records, 'No tracker records')
    return sorted(records, key=lambda r: (r['disclosed'], r['id']), reverse=True)


def publisher_counts(html):
    """Compare against the independently rendered headline figures, including blanks."""
    text = ' '.join(re.sub('<[^>]+>', ' ', html.decode('utf-8')).split())
    counts = []
    for phrase in ('breaches tracked', 'did not say'):
        matches = re.findall(r'\b([0-9][0-9,]*) ' + phrase + r'\b', text, re.I)
        require(len(set(matches)) == 1, 'Tracker total needs review')
        counts.append(int(matches[0].replace(',', '')))
    return counts


def summary(records):
    unknown = sum(r['users_affected'] is None for r in records)
    raw = json.dumps(records, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    return dict(count=len(records), knownCount=len(records)-unknown, unknownCount=unknown,
                firstDisclosure=min(r['disclosed'] for r in records),
                lastDisclosure=max(r['disclosed'] for r in records),
                sourceDate=max(r['record_updated'] for r in records),
                recordsSha256=hashlib.sha256(raw).hexdigest())


def snapshot(raw, html, cfg, stamp, previous=None):
    records = parse_csv(raw, stamp[:10])
    info = summary(records)
    total, unknown = publisher_counts(html)
    require(total == info['count'] and unknown == info['unknownCount'],
            'Tracker totals and CSV disagree')
    current = {r['id']: r for r in records}
    old = {r['id']: r for r in previous['records']} if previous else {}
    removed = sorted(old.keys() - current.keys())
    require(not set(removed).difference(cfg['approvedRemovals']),
            f'{len(removed)} prior tracker IDs missing. Review before publishing')
    if previous:
        require(stamp >= previous['checkedAt'] and info['sourceDate'] >= previous['sourceDate']
                and info['lastDisclosure'] >= previous['lastDisclosure'], 'Publication moved backwards')
        require(all(current[key]['record_updated'] >= old[key]['record_updated']
                    for key in old.keys() & current.keys()), 'Entry reverted to an older edition')
    delta = dict(initial=not previous, added=sorted(current.keys() - old.keys()) if previous else [],
                 revised=sorted(key for key in old.keys() & current.keys() if old[key] != current[key]),
                 removed=removed)
    return dict(checkedAt=stamp, sourceCount=total, sourceUnknownCount=unknown, **info,
                source=cfg['tracker'], attribution='CybersecurityNews.ca breach tracker',
                licence='https://creativecommons.org/licenses/by/4.0/',
                adaptation='Normalized public CSV. Whitespace and missing causes standardized, only distinct HTTPS citations retained.',
                csvSha256=hashlib.sha256(raw).hexdigest(), delta=delta, records=records)


def opc_index(raw, cfg, stamp):
    require(b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper(), 'Unexpected XML declaration')
    items, urls = [], set()
    for item in ET.fromstring(raw.decode('utf-8-sig')).findall('./channel/item'):
        title = public_text(item.findtext('title'))
        if not any(s.casefold() in title.casefold() for s in cfg['opcKeywords']):
            continue
        link = urljoin(cfg['opc'], item.findtext('link') or '')
        require(source_link(link) and link.startswith('https://www.priv.gc.ca/en/') and link != cfg['opc'],
                'Invalid privacy commissioner link')
        day = parsedate_to_datetime(item.findtext('pubDate')).date().isoformat()
        require(day <= stamp[:10] and link not in urls, 'Invalid or duplicate OPC item')
        urls.add(link)
        items.append(dict(title=title, url=link, date=day))
        if len(items) >= cfg['opcLimit']:
            break
    require(items, 'No relevant OPC notices')
    return dict(checkedAt=stamp, items=sorted(items, key=lambda item: item['date'], reverse=True))


def status_file(latest, opc, opc_status):
    info = {k: v for k, v in latest.items() if k not in ('records', 'delta')}
    delta = latest['delta']
    return dict(**info, delta={k: len(v) if isinstance(v, list) else v for k, v in delta.items()},
                opcStatus=opc_status, opcCheckedAt=opc['checkedAt'], opcCount=len(opc['items']))


def verify(latest, status, opc):
    day = datetime.strptime(latest['checkedAt'], TIMESTAMP).date().isoformat()
    rows = latest['records']
    require(rows and all(latest[k] == v for k, v in summary(rows).items()), 'Saved records disagree with summary')
    require(latest['sourceCount'] == len(rows) and latest['sourceUnknownCount'] == latest['unknownCount'],
            'Saved publisher totals disagree')
    require(len(rows) == len({r['id'] for r in rows}), 'Duplicate saved tracker ID')
    for row in rows:
        validate_record(row, day)
    require(status == status_file(latest, opc, status['opcStatus']), 'Mismatched public status file')
    require(status['opcStatus'] in ('current', 'retained', 'unavailable')
            and (status['opcStatus'] == 'unavailable') == (not opc['items'])
            and bool(opc['items']) == bool(opc['checkedAt']), 'Invalid OPC status')
    if opc['items']:
        opc_day = datetime.strptime(opc['checkedAt'], TIMESTAMP).date().isoformat()
        require(opc_day <= day and (status['opcStatus'] != 'current' or opc['checkedAt'] == latest['checkedAt']),
                'OPC check time mismatch')
        for item in opc['items']:
            require(source_link(item['url']) and item['url'].startswith('https://www.priv.gc.ca/en/')
                    and public_text(item['title']) and date.fromisoformat(item['date']).isoformat() <= opc_day,
                    'Invalid saved OPC headline')


def saved(folder):
    result = [json.loads((folder / name).read_text(encoding='utf-8'))
              for name in ('latest.json', 'status.json', 'opc.json')]
    verify(*result)
    return result


def write_json(path, obj):
    with NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as staged:
        json.dump(obj, staged, ensure_ascii=False, indent=2)
        staged.write('\n')
    os.chmod(staged.name, 0o644)
    os.replace(staged.name, path)


def refresh(root=ROOT, fetch=download):
    cfg = json.loads((root / 'sources.json').read_text(encoding='utf-8'))
    folder = root / 'data'
    folder.mkdir(exist_ok=True)
    publications = ('latest.json', 'status.json', 'opc.json')
    if any((folder / name).exists() for name in publications):
        old, _, opc = saved(folder)
    else:
        old, opc = None, dict(checkedAt=None, items=[])
    raw = fetch(cfg['csv'], cfg)
    html = fetch(cfg['tracker'], cfg)
    stamp = datetime.now(timezone.utc).strftime(TIMESTAMP)
    latest = snapshot(raw, html, cfg, stamp, old)
    try:
        fresh = opc_index(fetch(cfg['opc'], cfg), cfg, stamp)
        require(not opc['items'] or fresh['items'][0]['date'] >= opc['items'][0]['date'], 'Older OPC feed')
        opc, state = fresh, 'current'
    except (OSError, HTTPException, ValueError, ET.ParseError, TypeError, IndexError, OverflowError) as exc:
        state = 'retained' if opc['items'] else 'unavailable'
        print(f'::warning::OPC feed {state} ({type(exc).__name__})', file=sys.stderr)
    status = status_file(latest, opc, state)
    verify(latest, status, opc)
    # Publish from Git only after the entire staged set passes offline checks.
    for name, obj in [('latest.json', latest), ('opc.json', opc), ('status.json', status)]:
        write_json(folder / name, obj)
    return saved(folder)[1]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Validate checked-in snapshots without downloading')
    args = parser.parse_args()
    result = saved(ROOT / 'data')[1] if args.check else refresh()
    print(f"{result['checkedAt']} · {result['count']} tracker entries · {result['unknownCount']} without counts · "
          f"{result['opcCount']} OPC links ({result['opcStatus']})")
