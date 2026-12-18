"""One-time local importer. Never copy an Excel file into the repository."""
from datetime import datetime
import json
from pathlib import Path
import sys
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from opc import (FIELDS, CROSS, METADATA, START, END, BLANK, months, check, validate, fingerprint)

ROOT = Path(__file__).resolve().parents[1]
SHEET = 'Breach Reports Received'
HEADER = ('Complainant', 'Date Received', 'Status Code', 'Sector', 'Breach Type', 'Breach Cause',
          'No. Canadians Affected', 'OPC RROSH Assessment', 'Notification Compliance',
          'Breach Effort', 'Breach Influence')
COLUMNS = dict(category=0, status=2, breach=4, risk=7, notification=8, effort=9, influence=10)


def public_rows(path):
    # openpyxl is a local import dependency only. Read no other worksheet.
    from openpyxl import load_workbook
    from openpyxl.utils.datetime import CALENDAR_WINDOWS_1900
    check(not path.resolve().is_relative_to(ROOT))
    with ZipFile(path) as file:
        check(sum(z.file_size for z in file.infolist()) < 30_000_000)
        book = ET.fromstring(file.read('xl/workbook.xml'))
        visible = [s for s in book.find('{*}sheets') if s.get('state', 'visible') == 'visible']
        check(len(visible) == 1 and visible[0].get('name') == SHEET)
        rel = visible[0].get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
        link = next(e for e in ET.fromstring(file.read('xl/_rels/workbook.xml.rels')) if e.get('Id') == rel)
        target = link.get('Target')
        check(target.startswith('worksheets/') and '..' not in target)
        sheet = ET.fromstring(file.read('xl/' + target))
        check(not any(node.get('hidden') in ('1', 'true') for tag in ('row', 'col')
                      for node in sheet.findall('.//{*}' + tag)))
        check(sheet.find('.//{*}f') is None)
    workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        check(workbook.epoch == CALENDAR_WINDOWS_1900)
        source = workbook[SHEET]
        check(source.max_column == 12 and source.max_row == 1 + METADATA['total'])
        rows = source.values
        check(next(rows) == (*HEADER, None))
        yield from rows
    finally:
        workbook.close()


def empty(field):
    return dict.fromkeys(FIELDS[field], 0)


def aggregate(rows):
    by_month = {m: dict(month=m, total=0, **{k: empty(k) for k in FIELDS}) for m in months()}
    cross = {k: {other: {label: empty(other) for label in FIELDS[k]} for other in targets}
             for k, targets in CROSS.items()}
    first, last = END, START
    for row in rows:
        check(len(row) == 12 and row[11] is None)
        check(all(row[i] == 'Redacted under s24(1)' for i in (3, 5, 6)))
        check(isinstance(row[1], datetime))
        # The workbook displays a date. Drop its clock component without a timezone conversion.
        day = row[1].date().isoformat()
        check(START <= day <= END)
        first, last = min(first, day), max(last, day)
        record = by_month[day[:7]]
        record['total'] += 1
        # Every source row counts, even if all its visible values match another.
        labels = {}
        for k, i in COLUMNS.items():
            value = BLANK if row[i] is None else row[i]
            check(value in FIELDS[k] and (value != BLANK or row[i] is None))
            labels[k] = value
            record[k][value] += 1
        for key, targets in CROSS.items():
            for target in targets:
                cross[key][target][labels[key]][labels[target]] += 1
    check((first, last) == (START, END))
    output = dict(METADATA, months=list(by_month.values()), cross=cross)
    validate(output, pinned=False)
    return output


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Supply the path to the original workbook outside this repository.')
    data = aggregate(public_rows(Path(sys.argv[1])))
    print('Aggregate digest:', fingerprint(data))
    validate(data)
    dest = ROOT / 'editorial/opc-receipts.json'
    staged = dest.with_suffix('.tmp')
    staged.write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    staged.replace(dest)
    print('Verified monthly counts and full-release tables written.')
