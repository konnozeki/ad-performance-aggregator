"""Independent reference check for the official CSV and both output files."""
import csv
import sys
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

FIELDS = ('campaign_id', 'total_impressions', 'total_clicks', 'total_spend',
          'total_conversions', 'CTR', 'CPA')


def cents(text):
    # Parse the decimal as an exact rational, then require an integral cent value.
    # Fast path for ordinary two-decimal inputs; Decimal handles other valid forms.
    whole, sep, frac = text.partition('.')
    if whole.isascii() and whole.isdigit() and (not sep or
            (len(frac) <= 2 and frac.isascii() and frac.isdigit())):
        return int(whole) * 100 + int((frac + '00')[:2])
    scaled = Fraction(Decimal(text)) * 100
    if scaled.denominator != 1:
        raise ValueError(f'Spend not exactly representable in cents: {text!r}')
    return scaled.numerator


def fmt(value, places):
    if value is None:
        return ''
    # Fraction.__round__ implements exact half-even rounding.
    scaled = round(value * 10 ** places)
    sign = '-' if scaled < 0 else ''
    whole, frac = divmod(abs(scaled), 10 ** places)
    return f'{sign}{whole}.{frac:0{places}d}'


def main(source, outdir):
    totals = defaultdict(lambda: [0, 0, 0, 0])
    count = 0
    with source.open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            a = totals[r['campaign_id']]
            a[0] += int(r['impressions'])
            a[1] += int(r['clicks'])
            a[2] += cents(r['spend'])
            a[3] += int(r['conversions'])
            count += 1
    records = []
    for key, (i, c, s, v) in totals.items():
        ctr = Fraction(c, i) if i else None
        cpa = Fraction(s, 100 * v) if v else None
        row = dict(zip(FIELDS, (key, str(i), str(c), fmt(Fraction(s, 100), 2),
                                str(v), fmt(ctr, 4), fmt(cpa, 2))))
        records.append((key, ctr, cpa, row))
    checks = {
        'top10_ctr.csv': sorted((r for r in records if r[1] is not None),
                                key=lambda r: (-r[1], r[0]))[:10],
        'top10_cpa.csv': sorted((r for r in records if r[2] is not None),
                                key=lambda r: (r[2], r[0]))[:10],
    }
    for name, ranked in checks.items():
        with (outdir / name).open(newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            actual = list(reader)
        expected = [r[3] for r in ranked]
        if reader.fieldnames != list(FIELDS) or actual != expected:
            raise SystemExit(f'FAIL {name}: expected {expected!r}, got {actual!r}')
        print(f'PASS {name}: {len(actual)} rows, all columns and ordering match')
    print(f'Reference aggregation: {count:,} rows, {len(totals):,} campaigns')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: verify_official.py INPUT_CSV OUTPUT_DIRECTORY')
    main(Path(sys.argv[1]), Path(sys.argv[2]))
