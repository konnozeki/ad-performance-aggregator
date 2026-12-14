import csv
import io
import random
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from aggregator import FIELDS, OUTPUT_FIELDS, Totals, aggregate, fixed, main, rankings


class AggregatorTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'input.csv'

    def write(self, rows, header=FIELDS):
        with self.source.open('w', newline='', encoding='utf-8') as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)

    def test_weighted_ratios_and_zero_denominators(self):
        self.write([('A','2025-01-01',10,5,'0.10',0), ('A','2025-01-02',90,5,'0.20',2),
                    ('B','2025-01-01',100,20,'1.00',0), ('C','2025-01-01',0,0,'0.00',1)])
        totals, accepted, rejected = aggregate(self.source)
        self.assertEqual((accepted, rejected), (4, 0))
        self.assertEqual(totals['A'], Totals(100,10,Decimal('0.30'),2))
        self.assertEqual(totals['A'].ctr, Fraction(1,10))
        self.assertEqual(totals['A'].cpa, Fraction(3,20))
        self.assertIsNone(totals['B'].cpa)
        self.assertIsNone(totals['C'].ctr)
        ctr, cpa = rankings(totals)
        self.assertEqual([x[0] for x in ctr], ['B','A'])
        self.assertEqual([x[0] for x in cpa], ['C','A'])

    def test_top10_and_exact_ties(self):
        totals = {f'C{i:02}': Totals(100000, 1233, Decimal('1'), 1) for i in reversed(range(15))}
        totals['Z'] = Totals(100000,1234,Decimal('0.999'),1)
        ctr, cpa = rankings(totals)
        expected = ['Z'] + [f'C{i:02}' for i in range(9)]
        self.assertEqual([x[0] for x in ctr], expected)
        self.assertEqual([x[0] for x in cpa], expected)
        self.assertEqual(fixed(totals['Z'].ctr, 4), fixed(totals['C00'].ctr, 4))

    def test_header_only(self):
        self.write([])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(['--input',str(self.source),'--output',str(self.root/'out')]),0)
        for name in ('top10_ctr.csv','top10_cpa.csv'):
            self.assertEqual((self.root/'out'/name).read_text().strip(), ','.join(OUTPUT_FIELDS))

    def test_invalid_strict_and_skip(self):
        self.write([('A','2025-01-01',1,1,'0.1',1), ('A','2025-01-01',1,1,'NaN',1),
                    ('A','2025-01-01',-1,1,'0.2',1), ('A','2025-02-30',1,1,'0.2',1),
                    ('A','2025-01-01',1,1,'0.2'), ('A','2025-01-01',2,1,'0.2',1)])
        with self.assertRaisesRegex(ValueError,'CSV line 3'):
            aggregate(self.source)
        with redirect_stderr(io.StringIO()):
            totals, accepted, rejected = aggregate(self.source, skip_invalid=True)
        self.assertEqual((accepted,rejected),(2,4))
        self.assertEqual(totals['A'], Totals(3,2,Decimal('0.3'),2))

    def test_reordered_header_and_quoted_id(self):
        self.write([('2025-01-01','A,B',1,1,1,'1.25')],
                   ('date','campaign_id','impressions','clicks','conversions','spend'))
        self.assertEqual(aggregate(self.source)[0]['A,B'].spend, Decimal('1.25'))

    def test_missing_and_bad_header_cli(self):
        out = self.root/'out'
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(['--input',str(self.source),'--output',str(out)]),1)
            self.write([],('campaign_id',))
            self.assertEqual(main(['--input',str(self.source),'--output',str(out)]),1)
        self.assertFalse(out.exists())

    def test_rounding(self):
        self.assertEqual(fixed(Fraction(1,8),2),'0.12')
        self.assertEqual(fixed(Fraction(3,8),2),'0.38')
        self.assertEqual(fixed(Fraction(9999,10000),2),'1.00')
        self.assertEqual(fixed(None,2),'')
        self.assertEqual(fixed(Fraction(1,3),4),'0.3333')

    def test_cli_csv_values(self):
        self.write([('A','2025-01-01',4,1,'3.10',2),('B','2025-01-01',1,1,'0.10',0)])
        out = self.root/'out'
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(['--input',str(self.source),'--output',str(out)]),0)
        self.assertEqual((out/'top10_ctr.csv').read_text().splitlines()[1:],
                         ['B,1,1,0.10,0,1.0000,','A,4,1,3.10,2,0.2500,1.55'])
        self.assertEqual((out/'top10_cpa.csv').read_text().splitlines()[1:],
                         ['A,4,1,3.10,2,0.2500,1.55'])

    def test_permutation_and_partition_invariance(self):
        rng = random.Random(17)
        rows = [(f'C{i%17:02}','2025-01-01',rng.randrange(1,100),rng.randrange(0,20),
                 str(Decimal(rng.randrange(0,10000))/100),rng.randrange(0,5)) for i in range(1000)]
        self.write(rows)
        baseline = aggregate(self.source)[0]
        rng.shuffle(rows)
        self.write(rows)
        self.assertEqual(aggregate(self.source)[0],baseline)
        merged = {}
        for offset in range(0,len(rows),73):
            self.write(rows[offset:offset+73])
            for key, value in aggregate(self.source)[0].items():
                total = merged.setdefault(key,Totals())
                total.impressions += value.impressions
                total.clicks += value.clicks
                total.spend += value.spend
                total.conversions += value.conversions
        self.assertEqual(merged,baseline)
        self.assertEqual(rankings(merged),rankings(baseline))


if __name__ == '__main__':
    unittest.main()
