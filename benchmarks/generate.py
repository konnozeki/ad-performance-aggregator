"""Generate a reproducible synthetic CSV for local performance testing."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', required=True, type=Path)
parser.add_argument('--mib', type=int, default=1024)
args = parser.parse_args()
if args.mib <= 0:
    parser.error('--mib must be positive')
header = b'campaign_id,date,impressions,clicks,spend,conversions\n'
rows = [f'C{i:05},2025-01-01,{10000+i},{i%200},{i%100}.{i%100:02},{i%30}\n'.encode()
        for i in range(10000)]
block = b''.join(rows)
repeats = max(1, (args.mib * 1024**2 - len(header)) // len(block))
with args.output.open('wb') as stream:
    stream.write(header)
    for _ in range(repeats):
        stream.write(block)
print(f'bytes={args.output.stat().st_size} rows={repeats*len(rows)} campaigns={len(rows)}')
