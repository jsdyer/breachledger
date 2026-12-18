# Breach Ledger Canada

By Jeffrey Dyer · [Find a public report](https://coolcode.ca/breachledger/) · [Protect yourself](https://coolcode.ca/breachledger/protect/) · [Trends and sources](https://coolcode.ca/breachledger/trends/)

<!-- coolcode:guide -->
Search PowerSchool and compare Toronto student records with Cape Breton–Victoria staff records. A public report describes groups and cannot establish personal exposure. The printable checklist covers offline backups, payment outages and what to do after a notice.
<!-- /coolcode:guide -->

## How to use it

Enter an organization or service name. Open a report for its summary, tracker page and available HTTPS sources. Select a case guide to see official updates, evidence about AI use and specific next steps. The tracker can include reports under investigation, related reports about one event and international incidents with a Canadian connection. It has no private list of affected people.

Region is the publisher's label, so try Across Canada as well as a province. The dates on the search page refer to public disclosure in the tracker and can be approximate. A January 1 date may reflect year-level precision. The individual timelines distinguish discoveries, notices and subsequent changes. If a guide has a newer update than the tracker entry, check the dated primary links. AI labels are reviewed by hand. “Confirmed” means the organization itself stated AI was used, “reported” relays attributed reporting and “suspected” indicates a possibility. Unlabelled records give no answer either way.

The [AI comparison](https://coolcode.ca/breachledger/trends/#ai) puts each reviewed label beside the relevant dated statement. For example, possible use during wider network activity leaves the role of AI in a specific breach uncertain.

### Keep the checklist available offline

Choose [Get ready](https://coolcode.ca/breachledger/protect/#prepare), [Outage now](https://coolcode.ca/breachledger/protect/#during), [Breach notice](https://coolcode.ca/breachledger/protect/#notice) or [Suspect fraud](https://coolcode.ca/breachledger/protect/#fraud). For a notice, choose the types of information it mentions. Selecting SIN and email, for example, keeps the general steps and adds both sets of advice. Only the organization can tell you what was actually exposed. Verify messages through its own site or a known phone number.

- Print the current view or save it as a PDF to keep your ticks. **All steps** restores the full two-page checklist. Fill in contact details by hand and keep the printout safe.
- **Download offline copy** saves a self-contained HTML file. Open it in a browser, even with no connection. It always starts with the full, blank list. Ticks in the file last until you reload or close it. Without JavaScript the text, checkboxes and browser printing still work. Opening an online source requires a connection.
- The offline copy carries a review date. Download a new copy after updates. There is no background refresh. The separate original federal checklist is available in English and French.

## Sources and limits

- [CybersecurityNews.ca breach tracker](https://cybersecuritynews.ca/breaches) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The importer converts the [CSV](https://cybersecuritynews.ca/breaches/data.csv) to JSON, normalizes whitespace and missing causes, adds stable URL keys, sorts rows and retains distinct HTTPS citations. Follow each original permalink for the complete references including older HTTP links. CoolCode adds filters, case notes and charts. This data licence applies to the tracker, not all linked material.
- [Privacy Commissioner of Canada news RSS](https://www.priv.gc.ca/en/rss-feeds/) supplies selected title, date and link records. They can include findings, investigations and guidance. They never inflate report counts. If this secondary fetch fails, its last verified list stays separately dated and the status flags it.
- [Digital disruption checklist](https://www.cyber.gc.ca/en/guidance/digital-disruption-checklist), [Preparing for a digital disruption](https://www.cyber.gc.ca/en/guidance/preparing-digital-disruption-itsap10009) and linked federal guidance inform the independent checklist. For example, the Centre suggests a small amount of cash in small bills without specifying a dollar figure. All cases and protective steps link to their sources and carry separate review dates.

Bars count tracker records. Blank affected counts remain unknown. Published estimates can be upper bounds or include organizations. Never sum them into a count of Canadians or interpret reporting frequency as an attack rate. Broader search terms can match summaries, related services and named groups. A keyword match alone does not establish responsibility.

## Privacy

The app downloads a public index from this site. Typed searches, selections, watchlist terms and ticks are processed in the browser. A watchlist persists in local storage when you add names. Remove a name with its × button. Saving checklist progress is optional and off by default. Under **Save or clear ticks**, select **Remember** to save checked action IDs in this browser. These may reveal sensitive information about a breach. Uncheck **Remember** to delete the saved copy. The notice category choices are never stored or added to the address. The downloaded file uses no browser storage and includes no analytics, external scripts or remote assets. Avoid private information, including in URLs. These preferences share the coolcode.ca origin and are accessible to others using the same browser profile. There is no account or email alert service.

Opening a link sends the requested URL to its destination. The shared header, site search and aggregate tool counter follow [CoolCode commitments](https://coolcode.ca/about/#our-commitments). Public query links can preselect q, region, sector, year, status, cause and ai. The page never writes typed searches to its URL.

## Expand or customize

- Change search page size, featured links, extra aliases and section shortcuts in `presets.json`. For example, add `"translink":"TransLink"` to `features` and rebuild without downloading new data.
- Maintain `editorial/cases.json` using stable tracker slugs in `records`. Add a primary link, refer to it by local ID on each event, update the review date and keep source language on scope and confidence. For each AI label, mark exactly one sourced timeline entry with `"aiEvidence": true`. This supplies the date, wording and link for the comparison. The PowerSchool groups also support optional board links. SchoolCompass uses exact operator names for Toronto DSB and Cape Breton Victoria Regional Centre for Education. Only province and operator appear in that link. No personal role, dates or saved selection travel with it.
- Edit `editorial/protect.json` for sourced steps. Put an optional `topic` on a notice item and give it a matching label under `topics`. Items without a topic always appear in that section. The build checks topic coverage and creates both versions from the same steps. Check the print layout on Letter and A4 after edits. Keep existing checkbox IDs for unchanged actions and allocate fresh IDs when their meaning changes.
- `sources.json` contains the HTTPS source URLs, sizes, timeout, OPC headline filters and item limit. Only approve a missing record after checking a withdrawal or slug change with the publisher. List its exact previous ID under `approvedRemovals` for one refresh, update any editorial join and remove the temporary exception. Do not relax count or date checks to force a release.
- Data changes require `python3 scripts/refresh.py` from the repository root, followed by the checks below. The build alone uses the saved snapshot. No API key is required. Each edition of the three public files under `data/` belongs together. Git history retains prior baselines. Retrieve all three from the same commit to reproduce an edition.
- The importer checks exact column and row shape, missing counts and totals against the independently displayed publisher counters, deduplicated IDs, valid dates and URLs, prior ID retention and record-level date regressions. It checks a canonical SHA-256 over all records. Public dates and checked times are distinct. Do not substitute today's date for a source date or an editorial review.
- For template forks review the owner, app ID, canonical links and tool metadata before publication. Keep site navigation finalization after all generators.

## Test and publish

Use Python 3.12+, Node 24+ and the pinned browser test dependency. No client framework is required.

```sh
python3 scripts/refresh.py --check
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
python3 scripts/build.py
python3 -m pip install -r tests/browser-requirements.txt
python3 -m playwright install chromium
python3 tests/browser_smoke.py
python3 -m http.server 8000 --directory dist
```

The Pages job checks the tracker and regulator news at 03:24 and 15:24 UTC. To request an extra check, use Actions → Browser tool · Check and publish → Run workflow on main, or run `gh workflow run pages.yml --ref main`. Scheduled and manually dispatched runs refresh before testing. After tests, a separate job saves the validated data as the GitHub Actions bot with a fast-forward update. The workflow checks main again before publication. The last edition remains available if any required step fails. Source and guide reviews are separate. A scheduled download does not change a reviewed case or an AI label.

The schedule guard explicitly covers itself and pages.yml. After changing workflow names run `python3 scripts/add_schedule_guard.py --repository jsdyer/breachledger .github/workflows/pages.yml` and sync operations and freshness probes in the main CoolCode catalogue. The independent watchdog needs access to this repository. Its targets are updated from the hub.

Use GitHub Pages with GitHub Actions as the source. Commit reviewed files and push to main. The Pages workflow builds and tests the application before deployment. Pull requests never publish. To publish a manually refreshed edition, commit the three validated JSON files together. Keep the earlier deployed copy on failure. Confirm the deployed checkedAt and count against [status.json](https://coolcode.ca/breachledger/data/status.json), then run `CHECK_LIVE=1 python3 tests/browser_smoke.py`. The hub maintains catalogue entries, service checks, the shared Worker and independent monitoring.
