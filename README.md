# Ad Performance Aggregator

A Python CLI for the [FV-SEC001 challenge](https://github.com/flinters-vietnam/recruitment/tree/main/fv-sec-001-software-engineer-challenge). It streams CSV records, aggregates by campaign, and produces two deterministic rankings.

## Setup and usage

Requires Python 3.10 or newer; no third-party libraries. Download the original dataset from the challenge repository (Git LFS, ~363 MB compressed) and extract `ad_data.csv`. On Windows, use Python directly; Linux is recommended for peak RSS measurement.

```bash
python -m unittest discover -s tests -v
python aggregator.py --input ad_data.csv --output results/
```

Outputs: `results/top10_ctr.csv` and `results/top10_cpa.csv`. Both have the same seven columns in the order specified in the challenge. The CLI reports accepted/rejected rows, unique campaigns, elapsed seconds and peak process RSS on Linux/macOS. On Windows RSS is reported as unavailable; run in Ubuntu for a measured value. The timer includes parsing, validation, aggregation, ranking and CSV writing, but excludes downloading and extracting the dataset.

## Implementation and decisions

- `csv.reader` streams records and handles quoted fields. Header columns may be reordered but must match the specified schema exactly.
- One accumulator per campaign stores four additive totals. CTR and CPA are computed from totals, not averaged from row-level metrics. Duplicate records are counted, since no unique record key is specified.
- Python integers store counts without fixed-width overflow. `decimal.Decimal` sums spend under a 50-digit context with an inexact trap; unsupported precision fails instead of silently rounding. `fractions.Fraction` compares CTR/CPA exactly, before display rounding. `heapq.nsmallest` selects at most ten items per ranking with a lexicographic campaign ID tie-break.
- Zero impressions means undefined CTR and exclusion from the CTR ranking. Zero conversions means undefined CPA and exclusion from the CPA ranking. Undefined values are empty CSV fields. Fewer than ten eligible campaigns produce fewer than ten rows.
- Output uses the example's formatting: spend/CPA two decimal places and CTR four, round-half-even. The specification does not explicitly mandate a rounding rule or tie-break, so these are documented decisions. Spend is not rounded per input record.
- Empty campaign IDs, invalid calendar dates, negative metrics, non-finite spend and incorrect column counts are invalid. No cross-metric constraints (e.g. clicks <= impressions) are imposed because they are not specified. Blank lines are treated as malformed records. Strict mode fails with a nonzero exit status; `--skip-invalid` explicitly enables skipping malformed data records, reports the first five errors and counts all rejected rows. A damaged CSV stream (e.g. unclosed quote) or invalid header is fatal even in skip mode. Use a fresh output directory for each run; a failed run should not be treated as a valid result.
- Time complexity: expected O(N + K log 10), where N is record count and K is distinct campaigns. Memory: O(K) plus the current CSV record and fixed-size ranking heaps. This approach assumes campaign cardinality fits memory; extremely high cardinality requires disk-backed aggregation. No parallelism or external dependencies are needed for the baseline.

Standard-library modules: `argparse`, `csv`, `dataclasses`, `datetime`, `decimal`, `fractions`, `heapq`, `operator`, `pathlib`, `time`, `resource` (Unix), `sys`.

## Tests

Nine tests cover weighted ratios, zero denominators, top-10 limits, exact near-ties and deterministic ties, rounding, header-only input, malformed rows, strict and skip modes, reordered/quoted fields, missing files, CSV output, and permutation/partition invariance. See `benchmarks/tests.txt` for the execution log.

## Performance

The official dataset was run locally on December 14, 2026, using Python 3.10.12 on Linux x86-64, Intel Core i5-13400 (16 logical CPUs), and approximately 32 GB installed RAM (31 GiB reported by `free -h`). The implementation runs in a single process and single thread.

| Input bytes | Accepted rows | Rejected rows | Campaigns | Elapsed | Peak RSS |
|---:|---:|---:|---:|---:|---:|
| 1,043,304,870 | 26,843,544 | 0 | 50 | 43.366 s | 14.00 MiB |

Throughput: approximately 619,000 records/s (22.94 MiB/s of input processed). These are measurements from one run, not an average. All nine unit tests also passed on this machine (0.018 s).

All ten CTR results round to `0.0275` at four decimal places, so ranking the exact ratios before formatting is important. The observed campaign cardinality of 50 also supports keeping the aggregation state in memory rather than introducing disk-backed processing or parallel workers.

A reproducible synthetic run on Python 3.13.5/Linux x86-64 (Intel Xeon Platinum 8370C):

| Input bytes | Rows | Campaigns | Elapsed | Peak RSS |
|---:|---:|---:|---:|---:|
| 66,989,814 | 1,860,000 | 10,000 | 5.657 s | 97.39 MiB |

See `benchmarks/synthetic-64mib.txt`. To reproduce or scale:

```bash
python benchmarks/generate.py --output synthetic.csv --mib 1024
python aggregator.py --input synthetic.csv --output synthetic-results/
```

Synthetic workload repeats a fixed set of records; it is a throughput test, not representative of all possible real distributions. No extrapolated timing is reported as a measurement.

For the official dataset on Linux, save the CLI output with:

```bash
set -o pipefail
python aggregator.py --input ad_data.csv --output results/ | tee benchmarks/official.txt
```

The official run log is `benchmarks/official.txt`. The input dataset is not included in the repository.

An optional independent verifier (`benchmarks/verify_official.py`) uses a separate streaming implementation with integer monetary units and full sorting to compare both result files against the source. Run it from the repository root:

```bash
python benchmarks/verify_official.py ad_data.csv results/
```

It does not import the application or use its aggregation and formatting functions. Its monetary reference model supports values exactly representable in cents; it fails explicitly if the input has finer precision. Its official-dataset run is separate from the measured application benchmark.

The reference verifier passed on the official dataset on December 14, 2026 (see `benchmarks/verification.txt`):

```text
PASS top10_ctr.csv: 10 rows, all columns and ordering match
PASS top10_cpa.csv: 10 rows, all columns and ordering match
Reference aggregation: 26,843,544 rows, 50 campaigns
```

This verifies the submitted top-10 results against a separately computed reference across all 50 campaigns. The reference verification time is not included in the application benchmark.
