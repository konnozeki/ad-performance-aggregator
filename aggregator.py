"""Stream ad performance records and produce deterministic campaign rankings."""
import argparse
import csv
import heapq
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException, Inexact, localcontext
from fractions import Fraction
from operator import itemgetter
from pathlib import Path
from time import perf_counter

FIELDS = ('campaign_id', 'date', 'impressions', 'clicks', 'spend', 'conversions')
OUTPUT_FIELDS = ('campaign_id', 'total_impressions', 'total_clicks',
                 'total_spend', 'total_conversions', 'CTR', 'CPA')


@dataclass(slots=True)
class Totals:
    impressions: int = 0
    clicks: int = 0
    spend: Decimal = Decimal(0)
    conversions: int = 0

    @property
    def ctr(self):
        return Fraction(self.clicks, self.impressions) if self.impressions else None

    @property
    def cpa(self):
        return Fraction(self.spend) / self.conversions if self.conversions else None


def aggregate(source: Path, *, skip_invalid: bool = False):
    """Return campaign totals and row counts; reject invalid rows by default."""
    campaigns: dict[str, Totals] = {}
    accepted = rejected = 0
    with source.open(encoding='utf-8-sig', newline='') as stream, localcontext() as ctx:
        # Preserve decimal sums; never silently round a monetary input or total.
        ctx.prec = 50
        ctx.traps[Inexact] = True
        reader = csv.reader(stream, strict=True)
        header = next(reader, None)
        if header is None or len(header) != len(FIELDS) or set(header) != set(FIELDS):
            raise ValueError(f'Expected CSV header with columns: {", ".join(FIELDS)}')
        extract = itemgetter(*(header.index(field) for field in FIELDS))
        for row in reader:
            try:
                if len(row) != len(FIELDS):
                    raise ValueError('wrong number of fields')
                campaign, day, impressions, clicks, spend, conversions = extract(row)
                if not campaign.strip():
                    raise ValueError('empty campaign_id')
                if len(day) != 10 or date.fromisoformat(day).isoformat() != day:
                    raise ValueError('date must be YYYY-MM-DD')
                impressions, clicks, conversions = map(int, (impressions, clicks, conversions))
                spend = Decimal(spend)
                if min(impressions, clicks, conversions) < 0 or not spend.is_finite() or spend < 0:
                    raise ValueError('metrics must be finite and nonnegative')
                total = campaigns.get(campaign)
                if total is None:
                    total = Totals()
                # Calculate before mutation so a rejected row has no partial effect.
                new_spend = total.spend + spend
                total.impressions += impressions
                total.clicks += clicks
                total.conversions += conversions
                total.spend = new_spend
                campaigns[campaign] = total
                accepted += 1
            except (ValueError, DecimalException) as exc:
                message = f'CSV line {reader.line_num}: {exc}'
                if not skip_invalid:
                    raise ValueError(message) from exc
                rejected += 1
                if rejected <= 5:
                    print(f'Warning: {message}', file=sys.stderr)
    return campaigns, accepted, rejected


def rankings(campaigns: dict[str, Totals]):
    """Compare exact ratios, not rounded display values; break ties by ID."""
    top_ctr = heapq.nsmallest(10, (item for item in campaigns.items() if item[1].impressions),
                              key=lambda item: (-item[1].ctr, item[0]))
    top_cpa = heapq.nsmallest(10, (item for item in campaigns.items() if item[1].conversions),
                              key=lambda item: (item[1].cpa, item[0]))
    return top_ctr, top_cpa


def fixed(value, places: int) -> str:
    """Format an exact nonnegative rational using round-half-even."""
    if value is None:
        return ''
    value = Fraction(value)
    scale = 10 ** places
    whole, remainder = divmod(value.numerator * scale, value.denominator)
    doubled = remainder * 2
    if doubled > value.denominator or (doubled == value.denominator and whole % 2):
        whole += 1
    return f'{whole // scale}.{whole % scale:0{places}d}'


def write_results(directory: Path, top_ctr, top_cpa):
    directory.mkdir(parents=True, exist_ok=True)
    for name, items in (('top10_ctr.csv', top_ctr), ('top10_cpa.csv', top_cpa)):
        with (directory / name).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(OUTPUT_FIELDS)
            for campaign, total in items:
                writer.writerow((campaign, total.impressions, total.clicks, fixed(total.spend, 2),
                                 total.conversions, fixed(total.ctr, 4), fixed(total.cpa, 2)))


def peak_rss_mib():
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak / (1024 ** 2 if sys.platform == 'darwin' else 1024)
    except ImportError:
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path, help='Input CSV file')
    parser.add_argument('--output', required=True, type=Path, help='Output directory')
    parser.add_argument('--skip-invalid', action='store_true', help='Skip malformed data rows with warnings')
    args = parser.parse_args(argv)
    start = perf_counter()
    try:
        for name in ('top10_ctr.csv', 'top10_cpa.csv'):
            if args.input.resolve() == (args.output / name).resolve():
                raise ValueError('input path conflicts with an output file')
        campaigns, accepted, rejected = aggregate(args.input, skip_invalid=args.skip_invalid)
        write_results(args.output, *rankings(campaigns))
    except (OSError, ValueError, csv.Error, DecimalException) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
    elapsed = perf_counter() - start
    peak = peak_rss_mib()
    print(f'rows={accepted:,} rejected={rejected:,} campaigns={len(campaigns):,} elapsed_seconds={elapsed:.3f}')
    print(f'peak_rss_mib={peak:.2f}' if peak is not None else 'peak_rss_mib=unavailable')
    return 0


if __name__ == '__main__':
    sys.exit(main())
