"""Exercise the public OPC extract without depending on the private source files."""
from collections import Counter
from copy import deepcopy
import csv
from datetime import datetime
from importlib.util import find_spec
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import import_opc
import opc


class PublicExtract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / 'editorial/opc-receipts.json').read_text(encoding='utf-8'))

    def test_receipt_windows_and_release_scope(self):
        opc.validate(self.data)
        rows = self.data['months']
        self.assertEqual((rows[0]['month'], rows[-1]['month'], len(rows)), ('2023-04', '2026-11', 44))
        self.assertEqual((self.data['firstReceipt'], self.data['lastReceipt']), ('2023-04-03', '2026-11-16'))
        self.assertTrue(self.data['lastMonthPartial'])
        self.assertEqual(self.data['total'], 2622)
        self.assertEqual(rows[-1]['total'], 48)
        self.assertEqual(opc.fiscal('2024-03'), '2023–24')
        self.assertEqual(opc.fiscal('2024-04'), '2024–25')
        for year, expected, reports in [(2025, 386, 355), (2026, 499, 487)]:
            window = [m for m in rows if f'{year}-04' <= m['month'] <= f'{year}-10']
            self.assertEqual(sum(m['total'] for m in window), expected)
            self.assertEqual(sum(m['category']['Breach Report'] for m in window), reports)

    def test_blank_is_distinct_from_not_applicable_and_closed_is_not_a_finding(self):
        self.assertEqual(opc.totals(self.data, 'status'), {'Closed': 2369, 'Active': 253})
        self.assertEqual(opc.totals(self.data, 'category'),
                         {'Breach Report': 2565, 'P&E Breach': 54, 'CMU Breach': 3})
        self.assertEqual(opc.totals(self.data, 'risk'),
                         {'Likely': 1377, 'Unlikely': 501, 'Not applicable': 705, 'Not recorded': 39})
        cross = self.data['cross']
        self.assertEqual(cross['status']['notification']['Closed']['Not recorded'], 297)
        self.assertEqual(cross['status']['risk']['Active']['Not recorded'], 39)
        self.assertEqual(cross['risk']['notification']['Likely'],
                         {'Likely': 1099, 'Unlikely': 161, 'Not applicable': 23, 'Not recorded': 94})

    def test_csv_has_independent_monthly_distributions_and_no_case_fields(self):
        table = csv.DictReader(StringIO(opc.csv_text(self.data)))
        self.assertEqual(table.fieldnames, ['source', 'release', 'released', 'receipt_month',
                                          'fiscal_year', 'coverage', 'field', 'value', 'rows', 'monthly_total'])
        actual = {}
        sums = Counter()
        for row in table:
            month = row['receipt_month']
            self.assertEqual(row['release'], 'A-2026-00044')
            self.assertEqual(row['coverage'], 'Through 2026-11-16' if month == '2026-11' else 'Full month')
            key = month, row['field'], row['value']
            self.assertNotIn(key, actual)
            actual[key] = int(row['rows']), int(row['monthly_total'])
            sums[row['field']] += int(row['rows'])
        expected = {(m['month'], opc.LABELS[d], value): (count, m['total'])
                    for m in self.data['months'] for d in opc.FIELDS for value, count in m[d].items()}
        self.assertEqual(actual, expected)
        # Seven descriptions of one population. Never sum across fields.
        self.assertEqual(sums, {label: 2622 for label in opc.LABELS.values()})

    def test_structural_validation_rejects_more_than_digest_changes(self):
        changes = {
            'extra data': lambda x: x.update(records=['PRIVATE']),
            'row details': lambda x: x['months'][0].update(sector='PRIVATE'),
            'wrong type': lambda x: x.update(lastMonthPartial=1),
            'missing month': lambda x: x['months'].pop(),
            'repeated month': lambda x: x['months'][1].update(month='2023-04'),
            'boolean as zero': lambda x: x['months'][0]['status'].update(Active=False),
            'negative': lambda x: x['months'][0]['status'].update(Closed=74, Active=-1),
            'missing zero': lambda x: x['months'][0]['status'].pop('Active'),
            'wrong total': lambda x: x['months'][0].update(total=74),
            'unexpected join': lambda x: x['cross']['risk'].update(category={}),
            'wrong row sum': lambda x: x['cross']['status']['risk']['Active'].update(Likely=160),
            'wrong column sum': lambda x: x['cross']['status']['risk']['Active'].update(Likely=160, Unlikely=37),
        }
        for name, change in changes.items():
            with self.subTest(name=name):
                item = deepcopy(self.data)
                change(item)
                with self.assertRaises(ValueError):
                    opc.validate(item, pinned=False)

    def test_preserving_margins_is_not_enough_for_publication(self):
        item = deepcopy(self.data)
        # A swap can pass both row and column checks and still change the interpretation.
        matrix = item['cross']['status']['risk']
        for status, delta in [('Closed', 1), ('Active', -1)]:
            matrix[status]['Likely'] += delta
            matrix[status]['Unlikely'] -= delta
        opc.validate(item, pinned=False)
        with self.assertRaises(ValueError):
            opc.validate(item)
        with self.assertRaises(ValueError):
            opc.csv_text(item)


REDACTED = 'Redacted under s24(1)'
FIRST = ('Breach Report', datetime(2023, 4, 3, 23, 59, 59), 'Closed', REDACTED,
         'Unauthorized access', REDACTED, REDACTED, 'Likely', 'Not applicable',
         'Effort 1', 'Influence 0', None)
LAST = ('P&E Breach', datetime(2026, 11, 16, 7), 'Active', REDACTED,
        None, REDACTED, REDACTED, None, None, None, None, None)


class WorkbookImport(unittest.TestCase):
    def test_keep_duplicate_rows_and_drop_clock_and_redactions(self):
        # Isolate aggregation from the fixed full-release totals for this three-row example.
        with patch.object(import_opc, 'validate') as validate:
            data = import_opc.aggregate([FIRST, LAST, FIRST])
            validate.assert_called_once_with(data, pinned=False)
        first, last = data['months'][0], data['months'][-1]
        self.assertEqual((first['total'], last['total']), (2, 1))
        self.assertEqual(first['notification']['Not applicable'], 2)
        self.assertEqual(last['notification']['Not recorded'], 1)
        self.assertEqual(data['cross']['risk']['notification']['Likely']['Not applicable'], 2)
        self.assertEqual(data['cross']['breach']['risk']['Not recorded']['Not recorded'], 1)
        for forbidden in (REDACTED, '23:59:59', 'Breach Cause', 'Sector', 'No. Canadians Affected'):
            self.assertNotIn(forbidden, json.dumps(data))
        with self.assertRaises(ValueError):
            import_opc.aggregate([FIRST, LAST, FIRST])

    def test_unexpected_input_stops_before_validation_and_never_echoes_data(self):
        with patch.object(import_opc, 'validate') as validate:
            for i, bad in [(0, 'PRIVATE'), (1, '2023-04-03'), (1, datetime(2023, 4, 2)),
                           (1, datetime(2026, 11, 17)), (2, None), (3, 'PRIVATE'), (4, 'Not recorded'),
                           (5, 'PRIVATE'), (6, 700), (7, 'Unknown'), (8, ''), (9, 1), (10, 'Influence 8'),
                           (11, 'PRIVATE')]:
                row = list(FIRST)
                row[i] = bad
                with self.subTest(index=i, value=bad), self.assertRaises(ValueError) as error:
                    import_opc.aggregate([FIRST, row, LAST])
                self.assertNotIn('PRIVATE', str(error.exception))
            for rows in ([FIRST], [LAST], [FIRST, LAST[:-1]], [FIRST, LAST + ('PRIVATE',)]):
                with self.assertRaises(ValueError):
                    import_opc.aggregate(rows)
            validate.assert_not_called()


@unittest.skipUnless(find_spec('openpyxl'), 'Only the optional local workbook import uses openpyxl')
class WorksheetSelection(unittest.TestCase):
    def read_fixture(self, change=None):
        from openpyxl import Workbook
        book = Workbook()
        sheet = book.active
        sheet.title = 'Breach Reports Received'
        sheet.append([*import_opc.HEADER, None])
        sheet.append(FIRST)
        sheet['L2'].number_format = '0'  # The release has an empty, formatted twelfth column.
        other = book.create_sheet('Private')
        other['A1'] = 'PRIVATE'
        other.sheet_state = 'veryHidden'
        if change:
            change(book)
        raw = BytesIO()
        book.save(raw)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'synthetic.xlsx'
            with ZipFile(raw) as archive, ZipFile(path, 'w') as output:
                for file in archive.namelist():
                    blob = archive.read(file)
                    if file == 'xl/_rels/workbook.xml.rels':
                        # Match the release's relative worksheet relationship paths.
                        blob = blob.replace(b'Target="/xl/worksheets/', b'Target="worksheets/')
                    output.writestr(file, blob)
            with patch.dict(import_opc.METADATA, total=1):
                return list(import_opc.public_rows(path))

    def test_read_only_the_reviewed_visible_sheet(self):
        self.assertEqual(self.read_fixture(), [FIRST])
        with self.assertRaises(ValueError):
            list(import_opc.public_rows(ROOT / 'source.xlsx'))

    def test_hidden_cells_formula_or_changed_layout_stops_import(self):
        from openpyxl.utils.datetime import CALENDAR_MAC_1904
        changes = {
            'second visible sheet': lambda b: setattr(b['Private'], 'sheet_state', 'visible'),
            'hidden row': lambda b: setattr(b.active.row_dimensions[2], 'hidden', True),
            'hidden column': lambda b: setattr(b.active.column_dimensions['A'], 'hidden', True),
            'formula': lambda b: setattr(b.active['A2'], 'value', '=1+1'),
            'different header': lambda b: setattr(b.active['C1'], 'value', 'Unexpected'),
            'different epoch': lambda b: setattr(b, 'epoch', CALENDAR_MAC_1904),
        }
        for label, change in changes.items():
            with self.subTest(change=label), self.assertRaises(ValueError):
                self.read_fixture(change)


if __name__ == '__main__':
    unittest.main()
