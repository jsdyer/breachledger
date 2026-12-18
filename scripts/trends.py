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
    labels = {"reported": "Reported", "suspected": "Suspected", "confirmed": "Confirmed by the organization"}
    items = []
    for case in cases:
        if not case["ai"]:
            continue
        if not re.fullmatch("[a-z0-9-]+", case["id"]):
            raise ValueError("Unsafe case ID")
        items.append(f'<li><a href="../cases/{case["id"]}/">{esc(case["title"])}</a>'
                     f'<span>{labels[case["ai"]]} · Reviewed {day(case["reviewed"])}</span></li>')
    if not items:
        return ''
    return ('<section><h2>Where did AI come up?</h2>'
            '<p>These selected cases have a public source that mentions possible or confirmed AI use. '
            'Most notices don’t address AI, so we can’t estimate its prevalence.</p>'
            '<ul class="ai-cases">' + ''.join(items) + '</ul></section>')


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
    return f"""
<div class="trends">
  <section class="chart-intro">
    <h2>{total:,} public records · {start}–{end}</h2>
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
  <div class="editorial-grid">
    {ai_cases(cases)}
    <section><h2>Follow an organization</h2>
      <p>Try <a href="../?q=Bell+Canada">Bell Canada</a> or <a href="../?q=Global+Affairs+Canada">Global Affairs Canada</a>.
      Compare dates and notices to see what changed. A name can appear in several reports about one event, or in a report about a supplier.</p>
      <p><a href="../">Search all records →</a></p>
    </section>
  </div>
  <section id="regulator"><h2>Office of the Privacy Commissioner of Canada</h2>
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
