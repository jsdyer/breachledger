"""Server-render the same public guidance and sources with and without JavaScript."""
from datetime import date, datetime
from html import escape as e
import json
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import refresh
import trends


def day(raw):
    d = date.fromisoformat(raw[:10])
    return f'{d:%b} {d.day}, {d.year}'


def stamp(raw):
    dt = datetime.fromisoformat(raw.replace('Z', '+00:00')).astimezone(ZoneInfo("America/Halifax"))
    return f'{dt:%b} {dt.day}, {dt.year} · {dt:%H:%M %Z}'


def read(root, path):
    return json.loads((root/path).read_text(encoding='utf-8'))


def require(value, message):
    if not value:
        raise ValueError(message)


def url(value):
    parsed = urlsplit(value)
    require(parsed.scheme == 'https' and parsed.hostname and parsed.username is None
            and not any(c.isspace() for c in value) and '\\' not in value, 'Unsafe editorial link')
    return e(value)


def pack(value):
    return '<script type="application/json" id="payload">' + json.dumps(value, ensure_ascii=False,
        separators=(',', ':')).replace('<', r'\u003c').replace('>', r'\u003e').replace('&', r'\u0026') + '</script>'


def labelled(rows):
    result = {r['id']: r for r in rows}
    require(rows and len(result) == len(rows) and all(re.fullmatch('[a-z0-9-]+', x) for x in result),
            'Check for empty lists, duplicate or unsafe identifiers')
    return result


def check(cases, records, guide, config):
    ids = {r['id'] for r in records}
    lookup = labelled(cases)
    require(set(config['features']) | set(config['searchTerms']) <= set(lookup), 'Unknown featured case')
    require(0 < config['pageSize'] <= 100, 'Invalid page size')
    used = set()
    for c in cases:
        day(c['reviewed'])
        require(c['ai'] in (None, 'confirmed', 'suspected', 'reported'), 'Unverified AI classification')
        require(c['records'] and set(c['records']) <= ids and not used.intersection(c['records']),
                'Unmatched or shared source key for ' + c['id'])
        used.update(c['records'])
        links = labelled(c['links'])
        for link in links.values():
            url(link['url'])
        previous = ''
        for step in c['timeline']:
            day(step['date'])
            require(previous <= step['date'] <= c['reviewed'] and step['source'] in links, 'Check timeline')
            previous = step['date']
        require(previous, 'Timeline missing')
        if c['groups']:
            for group in labelled(c['groups']).values():
                for role in labelled(group['roles']).values():
                    require(role['source'] in links and role['summary'] and role['action'], 'Missing group source')
    sources = guide['sources']
    for ref in sources.values():
        url(ref['url'])
    sections = labelled(guide['sections'])
    require(set(sections) == set(config['shortcuts']), 'Checklist sections must match shortcuts')
    items = labelled([step for s in sections.values() for step in s['items']])
    for step in items.values():
        require(step['title'] and step['detail'] and step['sources'] and set(step['sources']) <= set(sources),
                'Checklist item lacks evidence')


def home(data, status, cases, config):
    links = ''.join(f'<a href="./cases/{key}/">{e(title)}</a>' for key, title in config['features'].items())
    public = [dict(id=c['id'], title=c['title'], ai=c['ai'], records=c['records'],
                   terms=c.get('terms', [])+config['searchTerms'].get(c['id'], [])) for c in cases]
    guides = ''.join(f'<li><a href="./cases/{c["id"]}/">{e(c["title"])}</a></li>'
                     for c in sorted(cases, key=lambda c:c['timeline'][-1]['date'], reverse=True))
    filters = ''.join(f'<label>{title}<select id="{key}"><option value="">{first}</option></select></label>'
        for key, title, first in [('region','Tracker region','All regions'),('sector','Sector','All sectors'),
                                  ('year','Disclosure year','All years'),('cause','Cause','Any cause'),
                                  ('status','Tracker status','Any status')])
    return f'''
    <section class="finder box" aria-label="Find a breach">
      <div class="searchrow">
        <label class="query"><span class="sr">Search organizations and public reports</span>
          <input id="search" type="search" maxlength="120" placeholder="Search organizations" autocomplete="off" spellcheck="false"></label>
        <button id="toggle" aria-expanded="false" aria-controls="filters">Filters</button>
        <button class="quiet" id="reset">Reset</button>
      </div>
      <div class="picks"><strong>Read a case</strong>{links}</div>
      <div id="filters" hidden><div class="filtergrid">{filters}
        <label>AI evidence<select id="ai"><option value="">All reports</option>
        <option value="any">Reviewed AI mentions</option><option value="confirmed">Confirmed by organization</option>
        <option value="reported">Reported</option><option value="suspected">Suspected</option></select></label></div>
        <p class="fine">Region is the tracker’s label. Also check “Across Canada” for national services.
        AI labels apply only to individually reviewed notices.</p>
      </div>
      <details id="watch"><summary>My watchlist <span id="watchcount"></span></summary>
        <p>Save organization names on this browser to check again when you return. Matches include mentions in summaries. No email alerts. Avoid personal details on shared devices.</p>
        <form id="save"><label class="sr" for="term">Organization to watch</label>
        <input id="term" maxlength="100" required placeholder="Organization name" autocomplete="off">
        <button class="primary">Add</button></form>
        <div class="picks" id="saved"></div>
        <label class="check"><input type="checkbox" id="only"> Only show watchlist matches</label>
        <p id="watchmsg" role="status"></p>
      </details>
    </section>
    <div class="columns">
      <section aria-label="Public reports">
        <div class="section-head"><h2 id="total" aria-live="polite">{data['count']:,} public reports</h2>
          <a href="./trends/">Explore trends →</a></div>
        <p class="fine" id="dates">Latest disclosure {day(data['lastDisclosure'])} · Checked {stamp(status['checkedAt'])}</p>
        <p id="sortnote" class="fine">Sorted by disclosure date. A listing cannot confirm your personal exposure.</p>
        <p class="fine">Saved edition · <a href="https://cybersecuritynews.ca/breaches">Check the publisher for newer reports</a></p>
        <noscript>Enable JavaScript to filter reports. The case guides and protection checklist work without it.</noscript>
        <div id="results">Loading the public index…</div><button hidden id="more">Show more</button>
      </section>
      <aside class="side">
        <div class="kit">
          <p class="kicker">Your next step</p>
          <h2>Protect yourself</h2>
          <a href="./protect/#notice">I received a breach notice <span>→</span></a>
          <a href="./protect/#fraud">I suspect fraud <span>→</span></a>
          <a href="./protect/#outages">Prepare for an outage <span>→</span></a>
          <a href="./protect/#backups">Test an offline backup <span>→</span></a>
          <a class="action" href="./protect/">Printable checklist →</a>
        </div>
        <div class="box"><h2>Who was affected?</h2><p>Read the timeline and guidance in each case.</p>
        <ul class="guides">{guides}</ul></div>
        <p class="fine">Selected public reports with a Canadian connection, including ongoing investigations.
        Dates and coverage vary. <a href="./trends/#sources">See how records are counted</a>.</p>
      </aside>
    </div>
    ''' + pack(dict(pageSize=config['pageSize'], cases=public, count=data['count'], checkedAt=data['checkedAt']))


def protection(doc, cfg):
    sections = []
    for section in doc['sections']:
        steps = []
        refs = {}
        for item in section['items']:
            for ref in item['sources']:
                refs[ref] = doc['sources'][ref]
            steps.append(f'''<li><label><input type="checkbox" id="step-{item['id']}" value="{item['id']}">
                <span><strong>{e(item['title'])}</strong>{e(item['detail'])}</span></label></li>''')
        evidence = ' · '.join(f'<a href="{url(ref["url"])}">{e(ref["name"])}</a>' for ref in refs.values())
        sid = section['id']
        kind = 'If something happens' if sid in ('notice', 'fraud') else 'Prepare ahead'
        sections.append(f'''<section id="{sid}" class="stepgroup box">
          <div class="section-head"><p class="kicker">{kind}</p><span class="counter"></span></div>
          <h2>{e(section["title"])}</h2>
          <ul>{"".join(steps)}</ul><p class="fine refs">{evidence}</p></section>''')
    jumps = ''.join(f'<a href="#{k}">{e(v)}</a>' for k,v in cfg['shortcuts'].items())
    return f'''
      <section class="box planbar">
        <nav class="picks" aria-label="Go to a checklist">{jumps}</nav>
        <div class="tools"><button id="print" class="primary">Print or save PDF</button>
        <label class="check"><input id="remember" type="checkbox"> Remember on this device</label>
        <button class="quiet" id="clear">Clear ticks</button></div>
        <div id="feedback" role="status">Ticks stay in this page unless you choose to save them. No personal details needed.</div>
      </section>
      <div class="columns plan">
        <div class="steps">{''.join(sections)}</div>
        <aside class="side">
          <div class="kit"><p class="kicker">Canadian Cyber Centre</p><h2>Keep a paper copy</h2>
            <p>Print this page now, while your devices and internet work. Keep the copy somewhere secure.</p>
            <a href="{url(doc['sources']['checklist']['url'])}">Original federal checklist ↗</a>
            <a href="https://www.cyber.gc.ca/sites/default/files/digital-disruption-checklist.pdf">Federal PDF ↗</a>
          </div>
          <div class="box"><h2>Related tools</h2>
            <ul class="guides"><li><a href="../">Find a breach notice</a></li>
            <li><a href="/scamtrace/">Check Canadian scam warnings</a></li>
            <li><a href="/pwncheck-kanon/">Password Exposure Check</a></li>
            <li><a href="/backupledger/">Review restic backup logs</a></li>
            <li><a href="/fraudpulse/">See Canadian fraud trends</a></li></ul>
          </div>
        </aside>
      </div>
      <p class="fine credit">Independent CoolCode summary of federal guidance · Reviewed {day(doc['reviewed'])}.
      The agencies linked here do not endorse this tool.</p>'''


def case_page(case, records):
    links = labelled(case['links'])
    def link(key):
        item = links[key]
        return f'<a href="{url(item["url"])}">{e(item["label"])}</a>'
    days = ''.join(f'<li><time datetime="{s["date"]}">{day(s["date"])}</time>'
        f'<div>{e(s["text"])}<div class="fine">{link(s["source"])}</div></div></li>'
        for s in reversed(case['timeline']))
    evidence = ''.join('<li>'+link(k)+'</li>' for k in links)
    controls = ''
    if case['groups']:
        boards = ''.join(f'<option value="{g["id"]}">{e(g["label"])}</option>' for g in case['groups'])
        controls = f'''<div id="groups" hidden>
          <label>School board or region<select id="board">{boards}</select></label>
          <label id="rolelabel">Whose records?<select id="role"></select></label>
          </div>''' + pack(case)
    badge = {None:'', 'confirmed':'AI use confirmed by the organization', 'reported':'AI use reported',
             'suspected':'AI use suspected'}[case['ai']]
    reports = ''.join(f'<li><a href="{url(records[k]["url"])}">Tracker record · {day(records[k]["disclosed"])}</a></li>'
                      for k in case['records'])
    more = ''
    if case['id'] == 'nexcol':
        more = '<li><a href="/field-notes/canada-federal-cyberattack-nexcol/">Read the NEXCOL field note</a></li>'
    return f'''
      <div class="columns">
        <div class="steps">
          <section class="box case">
            <div class="section-head"><p class="kicker">Reviewed {day(case['reviewed'])}</p>
            {f'<a href="../../trends/">{badge}</a>' if badge else ''}</div>
            <h2>Does this notice apply to me?</h2>
            {controls}
            <div aria-live="polite"><p id="summary">{e(case['summary'])}</p>
            <div class="advice"><h3>What to do</h3><p id="action">{e(case['action'])}</p>
            <a id="reference" hidden></a></div></div>
            <p class="fine">Only the organization can confirm your individual records. Use a trusted contact, especially if a message asks for money or credentials.</p>
          </section>
          <section class="box"><h2>What changed</h2><ol class="timeline">{days}</ol></section>
        </div>
        <aside class="side">
          <div class="kit"><h2>Next steps</h2>
            <a href="../../protect/#notice">I received a notice →</a>
            <a href="../../protect/#fraud">I suspect fraud →</a>
            <a href="../../">Find another organization →</a>
          </div>
          <div class="box"><h2>Sources &amp; follow-up</h2><ul class="guides">{evidence}{reports}{more}
            <li><a href="/pipeda-findings/">Explore Canadian privacy findings</a></li>
            <li><a id="schools" href="/schoolcompass/" hidden>Find schools in this board</a></li></ul></div>
        </aside>
      </div>'''


def generate(stage, root, tool, template, render_page):
    data, status, opc = refresh.saved(root/'data')
    cases = read(root, 'editorial/cases.json')
    doc = read(root, 'editorial/protect.json')
    cfg = read(root, 'presets.json')
    check(cases, data['records'], doc, cfg)
    (stage/'data').mkdir()
    for path in ('latest.json', 'status.json','opc.json'):
        (stage/'data'/path).write_bytes((root/'data'/path).read_bytes())
    routes = []
    def write(view, suffix, title, description, content):
        target = stage / suffix
        target.mkdir(exist_ok=True, parents=True)
        page = template.replace('data-view="home"', f'data-view="{view}"')
        page = page.replace(f'data-tab="{view}"', f'data-tab="{view}" aria-current="page"')
        if view == 'trends':
            page = page.replace('<!-- page-style -->','<link rel="stylesheet" href="../trends.css">')
        if suffix:
            page = re.sub(r'<title>.*?</title>', lambda m:'<title>'+e(title)+' · Breach Ledger Canada</title>', page)
        info = dict(tool, title=title, description=description, url=tool['url']+suffix)
        page = render_page(page, info, '../' * suffix.count('/') or './')
        (target/'index.html').write_text(page.replace('<!-- content -->', content), encoding='utf-8')
        routes.append('https://coolcode.ca'+info['url'])
    write('home', '', tool['title'], tool['description'], home(data,status,cases,cfg))
    write('protect','protect/', 'Your digital disruption checklist',
          'Prepare for an outage, protect your accounts or respond to a breach notice. Print the steps you may need offline.',
          protection(doc,cfg))
    write('trends','trends/', 'Trends and sources',
          'Explore public reports by year, region and sector. Follow Canadian privacy updates and see where the data is incomplete.',
          ('<p role="status">The latest regulator check failed. The headlines below are from the earlier dated copy.</p>'
           if status['opcStatus']=='retained' else '') + trends.render(data,opc,cases))
    records = {r['id']:r for r in data['records']}
    for case in cases:
        write('case','cases/'+case['id']+'/',case['title']+(' privacy notice' if case['id']=='sault' else ' data breach'),
              'See who may be affected, what changed and how to verify a notice with the organization.',
              case_page(case,records))
    (stage/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+
        ''.join('<url><loc>'+e(route)+'</loc></url>' for route in routes)+'</urlset>\n')
