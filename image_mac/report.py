"""Summarize local MuSE runs by frozen protocol and committed question IDs."""
import argparse
import json
from pathlib import Path


def summarize(directory):
    manifest = json.loads((directory / 'protocol.json').read_text())
    cohort = set(map(str, manifest['cohort']))
    rows = {}
    for file in directory.glob('sample-*.json'):
        row = json.loads(file.read_text())
        sid = str(row['sample_id'])
        if sid not in cohort or sid in rows:
            raise ValueError(f'Unexpected or duplicate sample {sid} in {directory}')
        rows[sid] = row
    for file in directory.glob('unscored-*.json'):
        row=json.loads(file.read_text())
        sid=str(row['sample_id'])
        if sid in rows or sid not in cohort:
            raise ValueError(f'Unexpected or duplicate terminal ID {sid}')
        import gzip
        with gzip.open(directory/f'trace-{sid}.jsonl.gz','rt') as f:
            rounds=sum(json.loads(l)['event'] in ('selected','react_action') for l in f)
        rows[sid]=dict(score=0,action_rounds=rounds)
    n = len(rows)
    total = sum(row['score'] for row in rows.values())
    rounds = sum(row['action_rounds'] for row in rows.values())
    return [manifest['model'], manifest['benchmark'], str(manifest['decode_seed']),
            manifest['mode'], manifest['backend'] if manifest['mode'] in ('v3-new', 'v3-lanes') else '—',
            manifest['profile'], str(len(manifest['tools'])), f'{n}/{len(cohort)}',
            f'{total / n:.1%}' if n else '—', f'{rounds / n:.2f}' if n else '—']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    print('| Model | Benchmark | Decode seed | Method | Evaluator | Profile | Tools | Completed | Accuracy | Mean rounds |')
    print('|' + '---|' * 10)
    summaries = [summarize(path.parent) for path in args.root.rglob('protocol.json')]
    for row in sorted(summaries):
        print('| ' + ' | '.join(row) + ' |')


if __name__ == '__main__':
    main()
