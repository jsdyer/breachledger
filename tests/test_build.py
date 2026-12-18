from collections import Counter
from html import escape, unescape
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from urllib.parse import parse_qsl
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build import ROOT, build, metadata
import trends


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for folder in ("web", "data", "editorial"):
            shutil.copytree(ROOT / folder, self.root / folder)
        for filename in ("tool.json", "README.md", "presets.json", "sources.json"):
            shutil.copyfile(ROOT / filename, self.root / filename)
        self.dist = self.root / "dist"

    def read(self, filename):
        return json.loads((self.root / filename).read_text(encoding="utf-8"))

    def write(self, filename, data):
        (self.root / filename).write_text(json.dumps(data), encoding="utf-8")

    def page(self, route=""):
        return (self.dist / route / "index.html").read_text(encoding="utf-8")

    def payload(self, route=""):
        page = self.page(route)
        match = re.search(r'<script type="application/json" id="payload">(.*?)</script>', page, re.S)
        self.assertIsNotNone(match)
        return json.loads(match[1])

    def edit(self, **changes):
        tool = json.loads((self.root / "tool.json").read_text())
        tool.update(changes)
        (self.root / "tool.json").write_text(json.dumps(tool))

    def test_build_is_scoped_to_web_and_escapes_metadata(self):
        (self.root / "private.txt").write_text("must not publish")
        self.edit(title='<img src=x onerror="bad()">')
        build(self.root)
        page = (self.root / "dist/index.html").read_text()
        self.assertIn('&lt;img', page)
        self.assertNotIn('<img src=x', page)
        self.assertNotIn('{{', page)
        self.assertIn('href="./style.css"', page)
        self.assertFalse((self.root / "dist/private.txt").exists())
        self.assertFalse((self.dist / "editorial").exists())
        self.assertFalse((self.dist / "presets.json").exists())
        self.assertFalse((self.dist / "sources.json").exists())
        for name in ("latest.json", "status.json", "opc.json"):
            self.assertEqual((self.root / "data" / name).read_bytes(),
                             (self.dist / "data" / name).read_bytes())
        self.assertTrue((self.root / "dist/.nojekyll").exists())

    def test_opc_publication_has_only_reviewed_monthly_counts_and_tables(self):
        build(self.root)
        source = self.read("editorial/opc-receipts.json")
        self.assertEqual(self.read("dist/data/opc-receipts.json"),source)
        payload = self.payload("opc")
        self.assertEqual(set(payload.pop("fields")),set(source["months"][0])-{"month","total"})
        self.assertEqual(payload,source)
        self.assertIn('src="../opc.mjs"',self.page("opc"))
        self.assertNotIn('src="../app.mjs"',self.page("opc"))
        self.assertIn('href="./opc/"',self.page())
        self.assertIn('href="../opc/"',self.page("trends"))
        previous = self.page("opc")
        for extension in ("xlsx", "PDF", "zip", "csv"):
            path = self.root / "web" / ("private."+extension)
            path.write_text("must not publish")
            with self.assertRaisesRegex(ValueError, "outside web/"):
                build(self.root)
            path.unlink()
            self.assertEqual(previous,self.page("opc"))
            self.assertFalse((self.dist / path.name).exists())
        source["months"][0]["records"] = ["PRIVATE"]
        self.write("editorial/opc-receipts.json",source)
        with self.assertRaisesRegex(ValueError, "OPC aggregate"):
            build(self.root)
        self.assertEqual(previous,self.page("opc"))

    def test_reporting_is_scoped_to_initialized_coolcode_tools(self):
        for owner, slug, enabled in [
            ("jsdyer", "coolcode-tool-template", False),
            ("another-owner", "my-tool", False),
            ("jsdyer", "my-tool", True),
        ]:
            with self.subTest(owner=owner, slug=slug):
                self.edit(id=slug, url=f"/{slug}/", source=f"https://github.com/{owner}/{slug}")
                build(self.root)
                page = (self.root / "dist/index.html").read_text()
                self.assertEqual('/assets/tool-metrics.js' in page, enabled)
                self.assertEqual('data-coolcode-commitments' in page, enabled)
                self.assertEqual('href="/about/#our-commitments"' in page, enabled)
                self.assertEqual(f'https://coolcode.ca/report/?tool={slug}' in page, enabled)
                self.assertNotIn("{{", page)

    def test_common_pages_are_opt_in_and_preserve_root_search_title_and_stats(self):
        self.edit(id="example", url="/example/", source="https://github.com/jsdyer/example")
        build(self.root)
        route = self.root / "dist/remove-duplicate-cities/index.html"
        self.assertFalse(route.exists())
        entry = self.root / "web/index.html"
        entry.write_text(entry.read_text().replace("<!-- content -->", "<!-- common-use-links -->"))
        entry.write_text(re.sub(r"<title>.*?</title>", "<title>Custom search title · CoolCode</title>",
                                entry.read_text(), count=1, flags=re.S))
        shutil.copytree(ROOT / "examples/common-pages", self.root / "common-pages")
        build(self.root)
        root = (self.root / "dist/index.html").read_text()
        self.assertIn("<title>Custom search title · CoolCode</title>", root)
        self.assertIn('href="./remove-duplicate-cities/"', root)
        self.assertIn('rel="canonical" href="https://coolcode.ca/example/"', root)
        page = route.read_text()
        self.assertIn("<title>Remove duplicate cities from a list · CoolCode</title>", page)
        self.assertIn('rel="canonical" href="https://coolcode.ca/example/remove-duplicate-cities/"', page)
        self.assertIn('src="../app.mjs"', page)
        self.assertIn('data-tool-id="example"', page)
        self.assertEqual(page.count('data-coolcode-commitments'), 1)
        self.assertIn('src="/assets/tool-metrics.js"', page)
        self.assertIn("Vancouver\nHalifax\nCharlottetown</textarea>", page)

    def test_rejects_invalid_common_page_paths_and_collisions(self):
        self.edit(id="example", url="/example/", source="https://github.com/jsdyer/example")
        entry = self.root / "web/index.html"
        entry.write_text(entry.read_text().replace("<!-- content -->", "<!-- common-use-links -->"))
        directory = self.root / "common-pages"
        directory.mkdir()
        manifest = directory / "manifest.json"
        for slug in ("../escape", "/absolute", "a/b", "x?name=1", ""):
            with self.subTest(slug=slug):
                manifest.write_text(json.dumps([{"slug": slug, "title": "T", "description": "D"}]))
                with self.assertRaises(ValueError):
                    build(self.root)
        manifest.write_text('[{"slug":"data","title":"Data","description":"Some data"}]')
        (self.root / "web/data").mkdir()
        with self.assertRaisesRegex(ValueError, "collides"):
            build(self.root)

    def test_navigation_on_nested_pages_is_independent_of_counting(self):
        self.edit(id="example", url="/example/", source="https://github.com/another-owner/example")
        folder = self.root / "web" / "records"
        folder.mkdir()
        for name, markup in {
            "index": "<HEAD>\n<title>Records</title></HEAD><body>One</body>",
            "count": '<head><script src="/assets/page-views.js"></script></head>',
            "layout": '<head><script src="/assets/tool-layout.js?v=2"></script></head>',
            "finder": '<head><script src="/assets/tool-finder.js"></script></head>',
            "isolated": "<head></head><body data-no-coolcode-layout></body>",
            "redirect": '<head><meta http-equiv="refresh" content="0;url=../"></head>',
            "fragment": "<p>Example</p>",
        }.items():
            (folder / (name + ".html")).write_text(markup)
        build(self.root)
        out = self.root / "dist" / "records"
        self.assertNotIn("tool-finder.js", (out / "index.html").read_text())
        self.edit(id="example", url="/example/", source="https://github.com/jsdyer/example")
        build(self.root)
        for path in out.glob("*.html"):
            text = path.read_text()
            self.assertEqual(text.count("tool-finder.js"), int(path.stem in {"index", "count", "finder"}))
            self.assertNotIn("tool-metrics.js", text)
        self.assertIn('referrerpolicy="no-referrer"', (out / "index.html").read_text())
        self.assertNotIn("tool-finder.js", (out.parent / "index.html").read_text())

    def test_printable_checklist_has_all_items_sources_and_working_shortcuts(self):
        build(self.root)
        doc = self.read("editorial/protect.json")
        page = self.page("protect")
        steps = [item for section in doc["sections"] for item in section["items"]]
        self.assertCountEqual(re.findall(r'id="step-([^"]+)"', page), [s["id"] for s in steps])
        for section in doc["sections"]:
            self.assertIn(f'href="#{section["id"]}"', page)
            self.assertIn(f'<section id="{section["id"]}"', page)
        for item in steps:
            self.assertIn(escape(item["detail"]), page)
            for key in item["sources"]:
                self.assertIn(f'href="{escape(doc["sources"][key]["url"])}"', page)
        self.assertIn("small bills", page)
        self.assertIn("encrypted external drive", page)
        self.assertIn("digital-disruption-checklist.pdf", page)
        self.assertIn('id="print"', page)
        self.assertNotIn("checked", re.search(r'<input [^>]*id="remember"[^>]*>', page)[0])

    def test_download_is_a_self_contained_copy_without_shared_scripts_or_tracking(self):
        build(self.root)
        page = self.page('protect')
        name = 'breach-ledger-checklist.html'
        self.assertIn(f'download="{name}"', page)
        offline = (self.dist/'protect'/name).read_text()
        self.assertIn('data-no-coolcode-layout', offline)
        self.assertIn('Content-Security-Policy', offline)
        self.assertNotRegex(offline, r'<(?:script|img)[^>]+ src=|<link |tool-(?:finder|metrics)|id="remember"')
        self.assertIn('noindex',offline)
        self.assertEqual(re.findall(r'id="step-([^"]+)"', page),
                         re.findall(r'id="step-([^"]+)"', offline))
        guide = self.read('editorial/protect.json')
        for topic, label in guide['topics'].items():
            self.assertIn(f'data-topic="{topic}"',offline)
            self.assertIn(escape(label), offline)
        for group in guide['sections']:
            for item in group['items']:
                self.assertIn(escape(item['detail']),offline)

    def test_notice_topics_must_be_valid_and_connected_to_an_action(self):
        doc = self.read('editorial/protect.json')
        doc['topics']['made-up'] = 'No matching steps'
        self.write('editorial/protect.json',doc)
        with self.assertRaisesRegex(ValueError, 'topic'):
            build(self.root)
        del doc['topics']['made-up']
        doc['sections'][0]['items'][0]['topic'] = 'contact'
        self.write('editorial/protect.json',doc)
        with self.assertRaisesRegex(ValueError, 'topic'):
            build(self.root)

    def test_case_pages_link_real_records_sources_and_response_steps(self):
        build(self.root)
        records = {r["id"]: r for r in self.read("data/latest.json")["records"]}
        cases = self.read("editorial/cases.json")
        root = "https://coolcode.ca/breachledger/"
        sitemap = ElementTree.parse(self.dist / "sitemap.xml")
        locations = [t.text for t in sitemap.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        routes = ["", "protect/", "trends/", "opc/"] + [f'cases/{c["id"]}/' for c in cases]
        self.assertCountEqual(locations, [root + path for path in routes])
        for case in cases:
            path = f'cases/{case["id"]}/'
            page = self.page(path)
            self.assertIn(f'href="./{path}"', self.page())
            self.assertIn(f'rel="canonical" href="{root + path}"', page)
            self.assertIn('src="../../app.mjs"', page)
            self.assertIn('href="../../protect/#notice"', page)
            self.assertIn('href="../../protect/#fraud"', page)
            self.assertIn(escape(case["summary"]), page)
            self.assertIn(escape(case["action"]), page)
            for key in case["records"]:
                self.assertIn(escape(records[key]["url"]), page)
            for link in case["links"]:
                self.assertIn(f'href="{escape(link["url"])}"', page)
            self.assertEqual(re.findall(r'<time datetime="([^"]+)"', page),
                             [step["date"] for step in reversed(case["timeline"])])

    def test_school_guidance_keeps_roles_and_unknown_coverage_separate(self):
        build(self.root)
        case = self.payload("cases/powerschool")
        roles = {(group["id"], role["id"]): role for group in case["groups"] for role in group["roles"]}
        self.assertIn("health card", roles["toronto", "recent-student"]["summary"])
        self.assertIn("250", roles["cape-breton", "staff-before"]["summary"])
        self.assertIn("ruled out", roles["cape-breton", "staff-after"]["summary"])
        self.assertIn("unknown", roles["other", "other"]["summary"])
        self.assertNotEqual(roles["toronto", "recent-student"]["source"],
                            roles["cape-breton", "staff-before"]["source"])

    def test_new_presets_and_checklist_items_survive_without_trusting_html(self):
        cfg = self.read("presets.json")
        cfg["pageSize"] = 17
        cfg["features"]["mcmaster"] = "Campus & staff"
        alias = "Test </script><script>untrusted()</script>"
        cfg["searchTerms"]["mcmaster"] = [alias]
        self.write("presets.json", cfg)
        guide = self.read("editorial/protect.json")
        guide["sections"][0]["items"].append(dict(id="extra-test", title="Extra test",
            detail="Test <printed> copies", sources=["checklist"]))
        self.write("editorial/protect.json", guide)
        build(self.root)
        home = self.payload()
        self.assertEqual(home["pageSize"], 17)
        self.assertIn(alias, next(c["terms"] for c in home["cases"] if c["id"] == "mcmaster"))
        self.assertNotIn(alias, self.page())
        self.assertIn("Campus &amp; staff", self.page())
        self.assertIn('id="step-extra-test"', self.page("protect"))
        self.assertIn("Test &lt;printed&gt; copies", self.page("protect"))

    def test_bad_editorial_references_cannot_replace_the_last_good_site(self):
        build(self.root)
        original = self.page("protect")
        for target, key, value in [
            ("item", "sources", ["unlisted-source"]),
            ("source", "url", "javascript:example()"),
            ("role", "source", "missing-board"),
            ("event", "source", "missing-notice"),
            ("link", "url", "https://user:password@example.org"),
            ("case", "records", ["absent-record"]),
            ("case", "ai", "unreviewed"),
        ]:
            with self.subTest(target=target, key=key):
                guide = self.read("editorial/protect.json")
                cases = self.read("editorial/cases.json")
                case = next(c for c in cases if c["id"] == "powerschool")
                objects = dict(item=guide["sections"][0]["items"][0], source=guide["sources"]["checklist"],
                               role=case["groups"][0]["roles"][0], event=case["timeline"][0],
                               link=case["links"][0], case=case)
                objects[target][key] = value
                self.write("editorial/protect.json", guide)
                self.write("editorial/cases.json", cases)
                with self.assertRaises(ValueError):
                    build(self.root)
                self.assertEqual(self.page("protect"), original)
                for name in ("protect.json", "cases.json"):
                    shutil.copyfile(ROOT / "editorial" / name, self.root / "editorial" / name)

    def test_chart_links_count_the_same_records_as_search(self):
        build(self.root)
        dataset = self.read("data/latest.json")
        records = dataset["records"]
        self.assertEqual(len(records), self.payload()["count"])
        expected = Counter()
        for record in records:
            expected["year", record["disclosed"][:4]] += 1
            expected["sector", record["sector"]] += 1
            expected["region", record["province_or_territory"]] += 1
        rows = re.findall(r'<a href="\.\./\?([^"]+)" class="bar-row">\s*<span>.*?</span><b>([\d,]+)</b>',
                          self.page("trends"))
        observed = {parse_qsl(unescape(q), strict_parsing=True)[0]: int(n.replace(",", "")) for q, n in rows}
        self.assertEqual(len(rows), len(expected))
        self.assertEqual(observed, expected)
        dataset["unknownCount"] += 1
        with self.assertRaisesRegex(ValueError, "totals"):
            trends.render(dataset, None, [])

    def test_url_matches_tool_id(self):
        self.edit(url="/different/")
        with self.assertRaises(ValueError): metadata(self.root)

    def test_requires_a_source_sentence_and_a_guide_note(self):
        (self.root / "README.md").write_text("# A tool")
        with self.assertRaisesRegex(ValueError, "README note"):
            metadata(self.root)
        self.edit(data_info={"mode": "local", "detail": ""})
        with self.assertRaisesRegex(ValueError, "homepage card"):
            metadata(self.root)

    def test_browser_access_is_explicit(self):
        self.edit(access="install")
        with self.assertRaisesRegex(ValueError, "immediately usable"):
            metadata(self.root)

    def test_failed_build_keeps_existing_output(self):
        build(self.root)
        existing = (self.root / "dist/index.html").read_bytes()
        self.edit(source="javascript:bad()")
        with self.assertRaises(ValueError): build(self.root)
        self.assertEqual((self.root / "dist/index.html").read_bytes(), existing)


if __name__ == "__main__": unittest.main()
