"""Build linked breakdowns directly from the records used for notice search."""
from collections import Counter
from datetime import date
from html import escape as esc
import re
from urllib.parse import urlencode, urlsplit


def day(value):
    d = date.fromisoformat(value[:10])
    return f"{d:%b} {d.day}, {d.year}"


def breakdown(title, key, groups, note):
    """All three views partition the same records. Each chart has its own scale."""
    high = max(groups.values())
    pairs = (sorted(groups.items(), reverse=True) if key == "year"
             else sorted(groups.items(), key=lambda x: (-x[1], x[0])))
    rows = []
    for label, count in pairs:
        query = esc(urlencode({key: label}))
        rows.append(f'<a href="../?{query}" class="bar-row">'
                    f'<span>{esc(label)}</span><b>{count:,}</b>'
                    f'<span class="track" aria-hidden="true"><span style="width:{100 * count / high:.3f}%"></span></span></a>')
    if key == "year" and len(rows) > 12:
        rows[12:] = ['<details><summary>Earlier years</summary>' + ''.join(rows[12:]) + '</details>']
    return (f'<section class="breakdown"><h3>{esc(title)}</h3><p>{esc(note)}</p>'
            + ''.join(rows) + '</section>')


def regulator(opc):
    items = []
    for item in (opc or {}).get("items", []):
        url = urlsplit(item["url"])
        if url.scheme != "https" or url.netloc not in ("priv.gc.ca", "www.priv.gc.ca"):
            raise ValueError("Unexpected regulator link")
        items.append(f'<li><time>{day(item["date"])}</time> <a href="{esc(item["url"])}">{esc(item["title"])}</a></li>')
    if not items:
        return '<p>No matching headlines available in this copy. Check the Commissioner’s news feed directly.</p>'
    return (f'<p>Headlines checked {day(opc["checkedAt"])} UTC. These can include investigations, guidance and decisions. '
            'They do not add to the tracker totals.</p><ul>' + ''.join(items[:3]) + '</ul>'
            + ('<details><summary>More headlines</summary><ul>' + ''.join(items[3:]) + '</ul></details>'
               if len(items) > 3 else ''))


def ai_cases(cases):
    labels = {"confirmed": "Confirmed by the organization", "reported": "Reported", "suspected": "Suspected"}
    groups = {key: [] for key in labels}
    for case in cases:
        level = case["ai"]
        evidence = [step for step in case["timeline"] if step.get("aiEvidence") is True]
        if level is None and not evidence:
            continue
        if level not in labels or len(evidence) != 1 or not evidence[0]["text"].strip():
            raise ValueError("Each AI label needs one sourced timeline entry for " + case["id"])
        if not re.fullmatch("[a-z0-9-]+", case["id"]):
            raise ValueError("Unsafe case ID")
        event = evidence[0]
        source = next((link for link in case["links"] if link["id"] == event["source"]), None)
        if not source or not source["label"].strip() or not source["url"].startswith("https://"):
            raise ValueError("Missing AI source for " + case["id"])
        row = (f'<li><strong class="confidence">{labels[level]}</strong>'
               f'<h3><a href="../cases/{case["id"]}/">{esc(case["title"])}</a></h3>'
               f'<p>{esc(event["text"])}</p>'
               f'<div class="fine"><a href="{esc(source["url"])}">{esc(source["label"])}</a>'
               f' · {day(event["date"])}<br>Reviewed {day(case["reviewed"])}</div></li>')
        groups[level].append(row)
    items = ''.join(row for rows in groups.values() for row in rows)
    if not items:
        return ''
    return ('<section id="ai"><div class="section-head"><h2>Did the attackers use AI?</h2>'
            '<a href="../?ai=any">See all reports with AI evidence →</a></div>'
            '<p>These labels reflect what each source says. Many notices say nothing about AI, '
            'so these cases can’t tell us how often attackers use it.</p>'
            '<ul class="ai-cases">' + items + '</ul></section>')


def render(dataset, opc, cases):
    records = dataset["records"]
    total = len(records)
    unknown = sum(r["users_affected"] is None for r in records)
    if not total or (total, unknown, total - unknown) != (
            dataset["count"], dataset["unknownCount"], dataset["knownCount"]):
        raise ValueError("Record totals disagree with the search index")
    years = Counter(r["disclosed"][:4] for r in records)
    sectors = Counter(r["sector"] for r in records)
    regions = Counter(r["province_or_territory"] for r in records)
    start, end = min(years), max(years)
    comparison = ai_cases(cases)
    return f"""
<div class="trends">
  <section class="chart-intro">
    <div class="section-head"><h2>{total:,} public records · {start}–{end}</h2>
    {'<a href="#ai">Compare AI evidence ↓</a>' if comparison else ''}</div>
    <p>Choose a row to read the matching notices. Each view counts each tracker record once.
    A longer bar means more records in that view. Coverage varies by year and place, so these counts cannot tell you how risky a service is or how fast attacks are growing.</p>
    <p class="caution"><strong>{unknown:,} of {total:,}</strong> records have no published count in the tracker.
    A blank count tells us nothing about the scale. Other counts can include organizations or overlap, so we don’t add them up.</p>
  </section>
  <div class="breakdowns">
    {breakdown('Disclosure year', 'year', years, 'The tracker date can be approximate. Only years with records appear.')}
    {breakdown('Sector', 'sector', sectors, 'Each record uses the sector assigned by the tracker.')}
    {breakdown('Location', 'region', regions, 'The tracker lists national reports separately from individual provinces and territories.')}
  </div>
  {comparison}
  <section><h2>Follow an organization</h2>
      <p>Try <a href="../?q=Bell+Canada">Bell Canada</a> or <a href="../?q=Global+Affairs+Canada">Global Affairs Canada</a>.
      Compare dates and notices to see what changed. A name can appear in several reports about one event, or in a report about a supplier.</p>
      <p><a href="../">Search all records →</a></p>
  </section>
  <section id="regulator"><h2>Office of the Privacy Commissioner of Canada</h2>
    <p><a href="../opc/">Explore 2,622 OPC records received from April 2023 to November 2026 →</a>
    Compare monthly receipts, harm assessments and notification compliance. These separate figures are excluded from the tracker counts above.</p>
    {regulator(opc)}
    <p><a href="https://www.priv.gc.ca/en/rss-feeds/">Official feeds</a> · <a href="https://coolcode.ca/pipeda-findings/">Explore PIPEDA findings</a></p>
  </section>
  <section id="sources"><h2>How to check the numbers</h2>
    <p>Data from the <a href="https://cybersecuritynews.ca/breaches">CybersecurityNews.ca breach tracker</a>
    under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
    CoolCode normalizes the records, groups them for these charts and adds separate case notes.
    The tracker includes incidents under investigation and cannot cover every breach in Canada.</p>
    <p>Checked {day(dataset["checkedAt"])} UTC · Most recent tracker edit {day(dataset["sourceDate"])}.
    Compare the <a href="../data/latest.json">snapshot used here (JSON)</a> with the
    <a href="https://cybersecuritynews.ca/breaches/data.csv">publisher’s current CSV</a>.
    For a year, count rows whose disclosure date starts with that year. For sectors and locations, count rows with the exact label.</p>
  </section>
</div>"""
