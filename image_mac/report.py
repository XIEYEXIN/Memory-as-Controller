"""Summarize local MuSE runs by frozen protocol and committed question IDs."""
import argparse
import json
from pathlib import Path

from .controller import MAC_MODES


def summarize(directory):
    manifest = json.loads((directory / 'protocol.json').read_text())
    if manifest['mode'] not in ('notool','react',*MAC_MODES):
        return None
    review = 'original_and_returned_images' if manifest['mode']=='bg-mac' else 'returned_images'
    if manifest['mode'] in MAC_MODES and manifest.get('review') != review:
        return None
    if manifest['mode']=='react' and (manifest.get('parser')!='single_json' or manifest.get('on_limit')!='fresh_with_notool_seed'
                                     or manifest.get('on_length')!='failed_step_feedback'):
        return None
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
            rounds=sum(json.loads(l)['event'] in ('selected','react_action','react_truncated','react_invalid','failed_step') for l in f)
        rows[sid]=dict(score=0,action_rounds=row.get('action_rounds',rounds))
    n = len(rows)
    total = sum(row['score'] for row in rows.values())
    rounds = sum(row['action_rounds'] for row in rows.values())
    profile=manifest['profile']
    vision=manifest.get('vision')
    if vision:
        profile+=f"/{vision['max_pixels']}px-{vision['transport']}"
    else:
        profile+='/legacy'
    if manifest['mode']=='react':
        profile += '/revised'
    return [manifest['model'], manifest['benchmark'], str(manifest['decode_seed']),
            manifest['mode'], manifest['backend'] if manifest['mode'] in MAC_MODES else '—',
            profile, str(len(manifest['tools'])), f'{n}/{len(cohort)}',
            f'{total / n:.1%}' if n else '—', f'{rounds / n:.2f}' if n else '—']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    print('| Model | Benchmark | Decode seed | Method | Evaluator | Profile | Tools | Completed | Accuracy | Mean rounds |')
    print('|' + '---|' * 10)
    summaries = [row for path in args.root.rglob('protocol.json') if (row := summarize(path.parent)) is not None]
    for row in sorted(summaries):
        print('| ' + ' | '.join(row) + ' |')


if __name__ == '__main__':
    main()
