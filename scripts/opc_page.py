"""Accessible static summary and application shell for the OPC disclosure."""
from html import escape
import json

import opc


def publish(stage, root, pack):
    data = json.loads((root / 'editorial/opc-receipts.json').read_text(encoding='utf-8'))
    opc.validate(data)
    # Stable series numbers in saved links even if JSON object keys were reordered.
    for m in data['months']:
        for field, names in opc.FIELDS.items():
            m[field] = {name: m[field][name] for name in names}
    (stage/'data/opc-receipts.json').write_text(
        json.dumps(data, ensure_ascii=False, separators=(',', ':'))+'\n', encoding='utf-8')
    (stage/'data/opc-monthly.csv').write_bytes(opc.csv_text(data).encode('utf-8'))
    periods = {}
    for m in data['months']:
        periods.setdefault(opc.fiscal(m['month']), []).append(m)
    buttons = []
    for fy, rows in periods.items():
        count = sum(r['total'] for r in rows)
        end = rows[-1]['month']
        caption = 'Through Nov 16' if end == opc.END[:7] else 'Apr – Mar'
        url = f"#from={rows[0]['month']}&amp;to={end}"
        buttons.append(f'<a href="{url}" class="fy"><span>{fy}</span><strong>{count:,}</strong>'
                       f'<small>{caption}</small></a>')
    options = ''.join(f'<option value="{k}">{escape(v)}</option>' for k, v in opc.LABELS.items())
    static = []
    for k, label in opc.LABELS.items():
        rows = ''.join(f'<li>{escape(name)} · <b>{n:,}</b></li>' for name,n in opc.totals(data,k).items())
        static.append(f'<h3>{escape(label)}</h3><ul>{rows}</ul>')
    return f"""
<div class="receipts">
  <div class="archive-line">
    <span>OPC release <b>{opc.FILE}</b> · December 18, 2026</span>
    <a href="#sources">Sources and limits</a>
  </div>
  <section class="period" aria-labelledby="received">
    <div class="period-head">
      <div><h2 id="received">When did reports arrive?</h2>
        <p>April 1 to March 31 fiscal years. The final year ends early in this extract.</p></div>
      <a class="compare-link" href="#from=2026-04&amp;to=2026-10">Compare April–October ↓</a>
    </div>
    <div class="periods">
      <a class="fy" href="#all"><span>All periods</span><strong>{data['total']:,}</strong><small>44 months</small></a>
      {''.join(buttons)}
    </div>
  </section>
  <p id="load-note">The charts and period controls require JavaScript. <a href="../data/opc-monthly.csv" download>Download the monthly counts</a> or read the source notes below.</p>
  <noscript><section class="box"><h2>All released records</h2>{''.join(static)}</section></noscript>
  <section id="interactive" class="box" aria-label="Explore by month of receipt" hidden>
    <div class="opc-controls">
      <label>Received from<select id="from"></select></label>
      <label>Through<select id="to"></select></label>
      <label>Explore by<select id="by">{options}</select></label>
      <button id="reset" class="quiet" type="button">Reset</button>
    </div>
    <p id="filter-note" role="status" hidden></p>
    <div class="dashboard">
      <div class="plot">
        <div class="plot-head">
          <div><p class="overline" id="period"></p><h2 id="series"></h2></div>
          <div id="selected-total" aria-live="polite"></div>
        </div>
        <div class="keys" id="legend"></div>
        <div class="columns-chart">
          <div class="scale" id="axis" aria-hidden="true"></div>
          <div id="chart" role="group" aria-label="Monthly row counts. Use arrow keys to move between months."></div>
          <div class="ticks" aria-hidden="true" id="ticks"></div>
        </div>
        <div class="readout" id="reading" role="status"></div>
        <p id="comparison"></p>
        <p id="partial" hidden>Stripes mark November 2026. Only November 1–16 is covered. End the range in October or earlier for a year-over-year comparison of up to 12 complete months.</p>
      </div>
      <section class="breakout" aria-labelledby="break-caption">
        <h3 id="break-caption"></h3>
        <p class="small">Choose a row to plot it. Shares use all records in this period.</p>
        <div id="choices"></div>
        <p id="field-note" class="small"></p>
      </section>
    </div>
    <div class="opc-actions">
      <button type="button" id="download">Save monthly CSV</button>
      <button type="button" id="share">Copy view link</button>
      <button type="button" id="print">Print</button>
      <span role="status" id="copy-status"></span>
    </div>
    <input type="text" readonly aria-label="View link" id="manual-link" hidden>
    <details id="monthly"><summary>Read the monthly figures as a table</summary>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Monthly counts"><table id="rows"></table></div>
    </details>
  </section>
  <section class="story">
    <div><p class="overline">Same months, one year apart</p>
      <h2>What changed between April and October?</h2>
      <p>Across all three labels, the OPC recorded 386 reports in those months of 2025 and 499 in 2026.
      That’s 113 more rows (+29.3%). Unauthorized access accounted for 90 of the 113 additional rows.</p>
      <p>Receipt volume alone cannot tell us how many breaches occurred.</p></div>
    <div class="paths">
      <a href="#from=2026-04&amp;to=2026-10&amp;by=breach&amp;value=0">Unauthorized access <b>303 → 393</b></a>
      <a href="#from=2026-04&amp;to=2026-10&amp;by=category&amp;value=0">“Breach Report” label only <b>355 → 487</b></a>
    </div>
  </section>
  <section class="box" id="assessments">
    <p class="overline">Full release · All {data['total']:,} rows</p>
    <h2>How did the assessments overlap?</h2>
    <p>Of 1,377 records marked “Likely” for real risk of significant harm (RROSH), 1,099 also had “Likely” for notification compliance. The two labels answer different questions. Neither establishes that harm occurred or that everyone received a notice.</p>
    <div id="matrix-panel" hidden>
      <div class="pair-controls"><label>Compare two fields<select id="pair"></select></label>
        <label>Show<select id="mode"><option value="counts">Counts</option><option value="percent">Share of each row</option></select></label></div>
      <p class="matrix-title" id="matrix-title"></p>
      <p class="small" id="scroll-hint">Scroll across the table to see all columns →</p>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Comparison table, scroll sideways for all fields"><table id="matrix"></table></div>
      <p class="small">These tables always cover the full release. The monthly filters above do not apply. Row percentages include blanks. Totals are counts.</p>
    </div>
    <aside><strong>Closed does not mean compliant.</strong> Of 436 blank notification fields, 297 were on closed records. A blank cannot tell us whether the organization notified anyone.</aside>
  </section>
  <section class="box" id="sources">
    <h2>What the records can tell us</h2>
    <p><b>Source</b> · {opc.SOURCE} (OPC), Access to Information release {opc.FILE}, signed December 18, 2026. CoolCode calculated the totals from the visible worksheet <i>Breach Reports Received</i>.</p>
    <p>The request covers April 1, 2023 through November 16, 2026. The first receipt was April 3. Dates refer to receipt by the OPC. There is no breach date, discovery date or closure date here. Status describes the file at extraction. Recent records have had less time to close.</p>
    <p>This separate dataset has no case IDs. We retained every row, including matching entries. We do not match them to <a href="../">public notices</a> or add them to the tracker totals. Sector, cause and the number of Canadians affected were withheld throughout.</p>
    <details><summary>Risk, notification and closure</summary>
      <p>“Likely” in RROSH concerns the risk of harm. In notification compliance it refers to the OPC’s recorded assessment of how the organization met its notification obligations. Neither label establishes an actual harm, a confirmed notice to every person or a final legal ruling.</p>
      <p>One historical workflow permitted a risk entry for reporting without a full assessment. Other instructions linked whether a notification entry was needed to the risk assessment. “Not applicable” is an explicit value. “Not recorded” represents a blank. A closed file could still receive follow-up.</p>
      <p class="small">Release package · pp. 72, 85, 132–136 and 258–260. See the <a href="https://www.priv.gc.ca/en/privacy-topics/privacy-for-businesses/privacy-breaches-at-your-business/gd_pb_201810/">OPC’s public breach reporting guidance</a> for current information.</p>
    </details>
    <details><summary>What do effort and influence mean?</summary>
      <p>Historical Appendix B describes approximate team effort. These bands cannot be converted into actual staff hours.</p>
      <ul><li><b>Effort 1</b> · Minimal review, up to about an hour.</li><li><b>Effort 2</b> · Brief follow-up, about 1–3 hours.</li>
        <li><b>Effort 3</b> · Consultation or analysis, about 3–5 hours.</li><li><b>Effort 4</b> · More involved work, roughly five hours or more.</li></ul>
      <p>Appendix C describes influence in the response process.</p>
      <ul><li><b>Influence 0</b> · None.</li><li><b>Influence 1</b> · Limited positive influence, such as pointing to guidance or asking for a report.</li>
        <li><b>Influence 2</b> · Direct, confirmed influence in this case, such as receiving a requested report.</li><li><b>Influence 3</b> · Setting broader expectations for future conduct.</li></ul>
      <p class="small">Release package · pp. 152–153. The codes cannot establish severity, harm prevented or regulatory effectiveness.</p>
    </details>
    <details><summary>Coverage, labels and procedural limits</summary>
      <p>The workbook calls its first field “Complainant”. We retain “Breach Report”, “P&amp;E Breach” and “CMU Breach” as supplied. We could not confirm a definition for the latter two, so we make no assumptions about their scope.</p>
      <p>Pages 1–54 repeat the worksheet records and add no rows to these counts. The rest of the package includes procedures from different contexts. In its response letter (p. 2), the OPC cautioned that some processes were out of date. It reported no records for item 6 of this request about system effectiveness. That answer cannot rule out other evaluations.</p>
      <p>This release is separate from A-2020-00064. The twice-daily notice refresh does not change these figures.</p>
    </details>
    <details><summary>Download the counts and check the method</summary>
      <p><a href="../data/opc-monthly.csv" download>Monthly counts (CSV)</a> · <a href="../data/opc-receipts.json" download>Counts and full-period tables (JSON)</a> · <a href="https://github.com/jsdyer/breachledger/blob/main/scripts/import_opc.py">Import code</a></p>
      <p>Each CSV field describes the same records. Sum one field at a time. Adding different fields or repeated monthly totals counts the same records more than once.</p>
      <p>Only aggregate counts are published. The files omit case rows, times of receipt, workbook metadata and correspondence. Filters run in your browser. Shared links encode only the selected view.</p>
    </details>
  </section>
</div>""" + pack(dict(**data, fields=opc.LABELS))
