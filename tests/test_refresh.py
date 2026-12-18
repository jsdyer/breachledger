"""Small synthetic tracker examples exercise the offline and refresh paths."""
from contextlib import redirect_stderr
import csv
from http.client import IncompleteRead
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import refresh as collector

CFG = json.loads((collector.ROOT / 'sources.json').read_text())
NOW = '2025-03-25T00:00:00Z'
ONE = dict(organization_incident='Example school, Ontario', disclosed='2024-02-14',
           sector='Education', province_or_territory='Ontario', users_affected='', cause='',
           status='People notified', summary='A "quoted" example\nwith a second line.',
           sources='http://archive.example/page https://example.org/news https://example.org/news',
           url=CFG['tracker']+'/one', record_updated='2024-02-15')
TWO = dict(ONE, organization_incident='Second organization', users_affected='0',
           url=CFG['tracker']+'/two', disclosed='2024-03-02', record_updated='2024-03-20',
           sources='http://archive.example/page')
THREE = dict(TWO, organization_incident='Additional organization', users_affected='50',
             url=CFG['tracker']+'/three')
NEWS = b"""<rss><channel>
<item><title>Outside topic</title></item>
<item><title>News release: Example data breach</title>
<link>/en/opc-news/example/</link><pubDate>Mon, 15 Apr 24 00:00:00 -0400</pubDate></item>
</channel></rss>"""


def csv_data(rows, fields=collector.FIELDS):
    stream = io.StringIO(newline='')
    out = csv.DictWriter(stream, fieldnames=fields)
    out.writeheader()
    out.writerows(rows)
    return stream.getvalue().encode('utf-8-sig')


def totals(count, unknown):
    return (f'<span>{count:,}</span><span>breaches tracked</span> '
            f'<span>Where disclosed; {unknown:,} did not say</span>').encode()


def sample(*rows, previous=None, cfg=CFG):
    return collector.snapshot(csv_data(rows), totals(len(rows), sum(not x['users_affected'] for x in rows)),
                              cfg, NOW, previous)


class CollectorTests(unittest.TestCase):
    def test_quoted_multiline_missing_and_zero_are_preserved(self):
        snapshot = sample(ONE, TWO)
        self.assertEqual((snapshot['count'], snapshot['unknownCount'], snapshot['knownCount']), (2, 1, 1))
        second, first = snapshot['records']
        self.assertEqual(first['organization_incident'], 'Example school, Ontario')
        self.assertEqual(first['summary'], 'A "quoted" example with a second line.')
        self.assertIsNone(first['users_affected'])
        self.assertEqual(second['users_affected'], 0)
        self.assertEqual(first['sources'], ['https://example.org/news'])
        self.assertEqual(second['sources'], [])
        self.assertEqual(first['cause'], 'Not disclosed')
        self.assertEqual(collector.publisher_counts(totals(10543, 1011)), [10543, 1011])

    def test_reordered_inputs_and_new_and_revised(self):
        old = sample(ONE, TWO)
        alternate = csv_data([TWO, ONE], list(reversed(collector.FIELDS)))
        later = collector.snapshot(alternate, totals(2, 1), CFG, NOW, old)
        self.assertEqual(later['recordsSha256'], old['recordsSha256'])
        self.assertEqual(later['delta'], dict(initial=False, added=[], revised=[], removed=[]))
        result = sample(dict(ONE, summary='Revised notice'), TWO, THREE, previous=old)
        self.assertEqual(result['delta'], dict(initial=False, added=['three'], revised=['one'], removed=[]))

    def test_missing_complete_last_row_duplicate_or_equal_size_substitution(self):
        old = sample(ONE, TWO)
        for rows in ([TWO], [TWO, TWO], [THREE, TWO], [THREE, ONE]):
            with self.subTest(n=len(rows)), self.assertRaises(ValueError):
                sample(*rows, previous=old)
        reviewed = sample(TWO, previous=old, cfg=dict(CFG, approvedRemovals=['one']))
        self.assertEqual(reviewed['delta']['removed'], ['one'])

    def test_reject_schema_partial_and_publisher_disagreement(self):
        raw = csv_data([ONE, TWO])
        for body, facts in [(raw, totals(2, 0)), (raw, totals(3, 1)), (raw, b'503'),
                            (raw.replace(b'users_affected', b'users'), totals(2, 1)),
                            (raw + b'partial,row\n', totals(2, 1)),
                            (csv_data([ONE]), totals(2, 1)),
                            (raw[:-6], totals(2, 1))]:
            with self.subTest(facts=facts), self.assertRaises(ValueError):
                collector.snapshot(body, facts, CFG, NOW)

    def test_reject_unsafe_citations_counts_email_and_dates(self):
        for changes in [dict(sources='javascript:alert(1)'), dict(sources='https://user:pass@example.org'),
                        dict(sources='https://example.org\\@evil.invalid/'), dict(sources=''),
                        dict(url='https://example.org/breaches/one'), dict(users_affected='5.6'),
                        dict(users_affected='-1'), dict(disclosed='2024-02-30'), dict(record_updated='2047-01-01'),
                        dict(summary='Contact any@example.org')]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                sample(dict(ONE, **changes))
        with self.assertRaisesRegex(ValueError, 'older edition'):
            sample(dict(ONE, record_updated=ONE['disclosed']), TWO, previous=sample(ONE, TWO))

    def test_offline_check_rejects_tampering(self):
        data = sample(ONE)
        opc = collector.opc_index(NEWS, CFG, NOW)
        status = collector.status_file(data, opc, 'current')
        collector.verify(data, status, opc)
        with self.assertRaises(ValueError):
            collector.verify(data, dict(status, count=2), opc)
        data['records'][0]['summary'] = 'Silently changed'
        with self.assertRaises(ValueError):
            collector.verify(data, status, opc)

    def test_opc_relative_link_topic_filter_and_unsafe_links(self):
        items = collector.opc_index(NEWS, CFG, NOW)['items']
        self.assertEqual(items, [dict(title='News release: Example data breach',
                                      url='https://www.priv.gc.ca/en/opc-news/example/', date='2024-04-15')])
        for body in [NEWS.replace(b'/en/', b'//example.org/en/'), NEWS.replace(b'breach', b'item'),
                     b'<!DOCTYPE rss>' + NEWS]:
            with self.assertRaises(ValueError):
                collector.opc_index(body, CFG, NOW)

    def test_partial_http_response_is_not_accepted(self):
        with patch.object(collector, 'urlopen') as call:
            obj = call.return_value.__enter__.return_value
            obj.status = 206
            with self.assertRaisesRegex(ValueError, 'Partial'):
                collector.download(CFG['csv'], CFG)
            obj.status = 200
            obj.geturl.return_value = CFG['csv']
            obj.headers.get.return_value = None
            obj.read.return_value = b'partial'
            obj.headers.get_all.return_value = ['7', '5000']
            with self.assertRaisesRegex(ValueError, 'length'):
                collector.download(CFG['csv'], CFG)

    def test_failure_preserves_last_good_files_and_opc_does_not_block_tracker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'sources.json').write_text(json.dumps(CFG))
            payload = {CFG['csv']: csv_data([ONE, TWO]), CFG['tracker']: totals(2, 1), CFG['opc']: NEWS}

            def fetch(url, cfg):
                if isinstance(payload[url], Exception):
                    raise payload[url]
                return payload[url]

            def files():
                return {p.name: p.read_bytes() for p in (root / 'data').glob('*.json')}

            initial = collector.refresh(root, fetch)
            self.assertEqual(initial['opcStatus'], 'current')
            original = files()
            payload[CFG['csv']] = csv_data([ONE])
            with self.assertRaises(ValueError):
                collector.refresh(root, fetch)
            self.assertEqual(files(), original)
            payload.update({CFG['csv']: csv_data([ONE, TWO, THREE]), CFG['tracker']: totals(3, 1),
                            CFG['opc']: IncompleteRead(b'broken RSS')})
            with redirect_stderr(io.StringIO()):
                fresh = collector.refresh(root, fetch)
            self.assertEqual((fresh['opcStatus'], fresh['count']), ('retained', 3))
            self.assertEqual(files()['opc.json'], original['opc.json'])


if __name__ == '__main__':
    unittest.main()
