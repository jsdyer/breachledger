"""Render the protection guide and its self-contained, network-free download."""
from base64 import b64encode
from hashlib import sha256
from html import escape as e
import re


def validate(doc):
    topics = doc['topics']
    used = set()
    for section in doc['sections']:
        for step in section['items']:
            if 'topic' in step:
                key = step['topic']
                if section['id'] != 'notice' or key not in topics or not re.fullmatch('[a-z0-9-]+', key):
                    raise ValueError('Unknown topic or topic outside breach notice')
                used.add(key)
    if not topics or set(topics) != used or not all(topics.values()):
        raise ValueError('Every notice topic needs a label and at least one action')


def choices(doc):
    options = ''.join(f'<label><input type="checkbox" value="{key}" autocomplete="off">'
                      f'{e(title)}</label>' for key, title in doc['topics'].items())
    return f'''<fieldset id="topics" hidden>
      <legend>What did the notice mention?</legend>
      <p class="fine">Select any that apply, or leave all blank to see every step. No personal details needed.</p>
      <div>{options}</div>
    </fieldset>'''


def group(section, doc):
    sid = section['id']
    scenario = sid if sid in ('during', 'notice', 'fraud') else 'prepare'
    kind = {'prepare':'Prepare ahead', 'during':'Service disruption',
            'notice':'Breach response', 'fraud':'Act now'}[scenario]
    items = []
    refs = {}
    for item in section['items']:
        for ref in item['sources']:
            refs[ref] = doc['sources'][ref]
        key = item['id']
        condition = f' data-topic="{item["topic"]}"' if 'topic' in item else ''
        items.append(f'''<li{condition}><label><input type="checkbox" id="step-{key}" value="{key}" autocomplete="off">
              <span><strong>{e(item['title'])}</strong>{e(item['detail'])}</span></label></li>''')
    evidence = ''.join(f'<a href="{e(ref["url"])}">{e(ref["name"])}</a>' for ref in refs.values())
    topics = ''
    if sid == 'notice':
        topics = '<a class="specific" href="#notice" hidden>Choose which details were exposed →</a>' + choices(doc)
    return f'''<section id="{sid}" class="stepgroup box" data-scenario="{scenario}">
      <div class="section-head"><p class="kicker">{kind}</p><span class="counter"></span></div>
      <h2>{e(section["title"])}</h2>
      {topics}
      <ul>{"".join(items)}</ul><div class="fine refs">{evidence}</div></section>'''


def render(doc, cfg, reviewed, offline=False):
    groups = ''.join(group(s,doc) for s in doc['sections'])
    scenarios = {'prepare':'Get ready', 'during':cfg['shortcuts']['during'],
                 'notice':cfg['shortcuts']['notice'], 'fraud':'Suspect fraud', 'all':'All steps'}
    jumps = ''.join(f'<a href="#{sid}">{e(label)}</a>' for sid,label in scenarios.items())
    prepare = ''.join(f'<a href="#{sid}">{e(label)}</a>' for sid,label in cfg['shortcuts'].items()
                      if sid not in scenarios)
    download = '' if offline else '''<a id="download" href="./breach-ledger-checklist.html"
        download="breach-ledger-checklist.html">Download offline copy</a>'''
    remember = '' if offline else '''<label class="check"><input id="remember" type="checkbox" autocomplete="off">
        Remember ticks on this device</label>'''
    feedback = ('This copy starts blank each time. Print to keep your ticks. Source links need internet.'
                if offline else 'Ticks stay in this tab unless you save them. The offline copy starts blank.')
    related = '' if offline else '''<div class="box"><h2>Related tools</h2>
        <ul class="guides"><li><a href="../">Find a breach notice</a></li>
        <li><a href="/scamtrace/">Check Canadian scam warnings</a></li>
        <li><a href="/pwncheck-kanon/">Password Exposure Check</a></li>
        <li><a href="/backupledger/">Review restic backup logs</a></li>
        <li><a href="/fraudpulse/">See Canadian fraud trends</a></li></ul>
      </div>'''
    return f'''
      <section class="box planbar" id="all" aria-label="Checklist options">
        <nav class="scenarios" aria-label="Choose your situation">{jumps}</nav>
        <div class="progress-row" hidden>
          <progress id="progress" aria-label="Checklist progress"></progress>
          <span id="count" role="status"></span>
        </div>
        <div class="tools"><button id="print" class="primary" hidden>Print or save PDF</button>
          {download}<a class="no-js" href="{e(doc['sources']['checklist']['url'])}">Federal checklist ↗</a>
        </div>
        <details class="preferences" hidden><summary>{'Clear ticks' if offline else 'Save or clear ticks'}</summary>
          <div>{remember}<button class="quiet" id="clear">Clear all ticks</button></div>
          <p id="feedback" role="status">{feedback}</p>
        </details>
        <noscript>Use your browser’s print command to keep a copy. All steps are shown.</noscript>
      </section>
      <div class="columns plan">
        <div class="steps" id="prepare">
          <nav class="jump-links" aria-label="Preparation sections">{prepare}</nav>
          {groups}
          <a href="#all" class="return-link">↑ Back to all steps</a>
          <section class="paper" aria-label="Fill in by hand">
            <p><a href="{e(doc['sources']['credit']['url'])}">Free credit reports by mail</a> · Equifax Canada 1-800-465-7166 · TransUnion Canada 1-800-663-9980</p>
            <h2>Write these down and keep this page secure</h2>
            <div><span>Bank phone</span><span>Out-of-area contact</span></div>
            <div><span>Meeting place</span><span>Check-in times</span></div>
          </section>
        </div>
        <aside class="side">
          <div class="kit help" data-help="response">
            <p class="kicker">Canada</p><h2>Where to get help</h2>
            <p>Money missing? Call your bank immediately using the number on your card or statement.</p>
            <a href="{e(doc['sources']['national']['url'])}">Report fraud online ↗</a>
            <a href="tel:+18884958501">Anti-Fraud Centre · 1-888-495-8501</a>
            <a href="{e(doc['sources']['credit']['url'])}">Get both free credit reports ↗</a>
            <a href="#fraud" id="fraud-next">See fraud steps →</a>
          </div>
          <div class="kit" data-help="planning"><p class="kicker">Canadian Cyber Centre</p>
            <h2>Keep a paper copy</h2>
            <p>Print a copy while you have power. Store it safely with the phone numbers you’ll need.</p>
            <a href="{e(doc['sources']['checklist']['url'])}">Original federal checklist ↗</a>
            <a href="https://www.cyber.gc.ca/sites/default/files/digital-disruption-checklist.pdf">Federal PDF · English ↗</a>
            <a href="https://www.cyber.gc.ca/fr/orientation/liste-verification-cas-perturbation-numerique" lang="fr">Liste officielle en français ↗</a>
          </div>
          {related}
        </aside>
      </div>
      <p class="fine credit">Independent CoolCode summary of federal guidance · Reviewed {e(reviewed)}.
      The agencies linked here do not endorse this tool.</p>'''


def write_download(stage, doc, cfg, reviewed):
    # The file must work from disk with no shared site code, assets, storage or requests.
    script = (stage/'checklist.js').read_text(encoding='utf-8')
    style = (stage/'style.css').read_text(encoding='utf-8')
    if '</script' in script.lower() or '</style' in style.lower():
        raise ValueError('Unsafe inline asset')
    digest = b64encode(sha256(script.encode()).digest()).decode()
    html = f'''<!doctype html>
<html lang="en-CA"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Offline checklist · Breach Ledger Canada</title><style>{style}</style></head>
<body data-view="protect" data-no-coolcode-layout data-offline>
<header class="top"><div class="wrap hero"><div>
  <h1>Digital disruption checklist</h1>
  <p class="lede">Breach Ledger Canada · Offline copy · Reviewed {e(reviewed)}</p>
  <p class="offline-note">Ticks last until you close or reload this page. Print to keep them.
  <a href="https://coolcode.ca/breachledger/protect/">Check for updates online</a></p>
</div></div></header>
<main class="wrap" id="main">{render(doc,cfg,reviewed,offline=True)}</main>
<script>{script}</script></body></html>'''
    (stage/'protect'/'breach-ledger-checklist.html').write_text(html,encoding='utf-8')
