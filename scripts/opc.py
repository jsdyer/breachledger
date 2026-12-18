"""Only aggregate counts from the reviewed disclosure are allowed into the site."""
from collections import Counter
import csv
from hashlib import sha256
import io
import json

SOURCE = 'Office of the Privacy Commissioner of Canada'
FILE = 'A-2026-00044'
RELEASE = '2026-12-18'
START = '2023-04-03'
END = '2026-11-16'
BLANK = 'Not recorded'
ASSESSMENTS = ('Likely', 'Unlikely', 'Not applicable', BLANK)
FIELDS = {
    'breach': ('Unauthorized access', 'Unauthorized disclosure', 'Theft', 'Loss', 'Other', BLANK),
    'status': ('Closed', 'Active'),
    'category': ('Breach Report', 'P&E Breach', 'CMU Breach'),
    'risk': ASSESSMENTS,
    'notification': ASSESSMENTS,
    'effort': ('Effort 1', 'Effort 2', 'Effort 3', 'Effort 4', BLANK),
    'influence': ('Influence 0', 'Influence 1', 'Influence 2', 'Influence 3', BLANK),
}
LABELS = dict(breach='Breach type', status='Status code', category='Complainant label',
              risk='OPC RROSH assessment', notification='Notification compliance',
              effort='Breach effort', influence='Breach influence')
# Full-release tables only. Do not link these to individual months or named incidents.
CROSS = {'risk': ('notification',), 'status': ('notification', 'risk'),
         'breach': ('risk', 'notification')}
TOTALS = dict(breach=(2054, 408, 78, 67, 9, 6), status=(2369, 253), category=(2565, 54, 3),
              risk=(1377, 501, 705, 39), notification=(1417, 174, 595, 436),
              effort=(1614, 646, 109, 25, 228), influence=(1796, 526, 40, 26, 234))
METADATA = dict(source=SOURCE, reference=FILE, released=RELEASE, firstReceipt=START,
                lastReceipt=END, lastMonthPartial=True, total=2622)
# Digest of the reviewed public aggregate object only. No source file fingerprint.
REVIEWED = 'c9698024333396db943b477e55fdcac5f9eb5a60bd050dca9c5f1eebe96f2ff3'


def number(month):
    year, m = map(int, month[:7].split('-'))
    return year * 12 + m - 1


def months():
    return [f'{i//12}-{1+i%12:02}' for i in range(number(START), number(END)+1)]


def fiscal(month):
    y = int(month[:4]) - int(month[5:7] < '04')
    return f'{y}–{(y+1)%100:02}'


def fingerprint(data):
    return sha256(json.dumps(data, separators=(',', ':'), sort_keys=True).encode()).hexdigest()


def check(condition):
    if not condition:
        raise ValueError('Unexpected OPC aggregate. Review source, schema and all published totals.')


def counts(record, field):
    check(type(record) is dict and set(record) == set(FIELDS[field]))
    check(all(type(v) is int and v >= 0 for v in record.values()))
    return sum(record.values())


def totals(data, key):
    return {k: sum(row[key][k] for row in data['months']) for k in FIELDS[key]}


def validate(data, *, pinned=True):
    check(type(data) is dict and set(data) == set(METADATA) | {'months', 'cross'})
    check(all(data[k] == v and type(data[k]) is type(v) for k, v in METADATA.items()))
    check(type(data['months']) is list and len(data['months']) == len(months()))
    fiscal_totals = Counter()
    for month, row in zip(months(), data['months']):
        check(type(row) is dict and set(row) == {'month', 'total', *FIELDS})
        check(row['month'] == month and type(row['total']) is int and row['total'] >= 0)
        fiscal_totals[fiscal(month)] += row['total']
        for field in FIELDS:
            check(counts(row[field], field) == row['total'])
    check(sum(fiscal_totals.values()) == data['total'])
    check(list(fiscal_totals.values()) == [692, 683, 700, 547])
    summary = {field: totals(data, field) for field in FIELDS}
    for field in FIELDS:
        check(tuple(summary[field].values()) == TOTALS[field])
    check(type(data['cross']) is dict and set(data['cross']) == set(CROSS))
    for key, targets in CROSS.items():
        matrices = data['cross'][key]
        check(type(matrices) is dict and set(matrices) == set(targets))
        for target in targets:
            table = matrices[target]
            check(type(table) is dict and set(table) == set(FIELDS[key]))
            for label in FIELDS[key]:
                check(counts(table[label], target) == summary[key][label])
            for label in FIELDS[target]:
                check(sum(row[label] for row in table.values()) == summary[target][label])
    if pinned:
        check(fingerprint(data) == REVIEWED)


def csv_text(data):
    validate(data)
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(['source', 'release', 'released', 'receipt_month', 'fiscal_year',
                     'coverage', 'field', 'value', 'rows', 'monthly_total'])
    for row in data['months']:
        m = row['month']
        coverage = 'Through ' + END if m == END[:7] else 'Full month'
        for field, labels in FIELDS.items():
            for label in labels:
                writer.writerow([SOURCE, FILE, RELEASE, m, fiscal(m), coverage, LABELS[field],
                                 label, row[field][label], row['total']])
    return output.getvalue()
