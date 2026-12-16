"""Write isolated benchmark configs. No predictions, labels or media are exported."""
import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VARIANTS = ('v3-lanes', 'v3-fixed')
MODES = ('notool', 'react', *VARIANTS)


def ids_for(bench, root):
    if bench == 'osibench':
        ids = json.loads((ROOT/'osibench-ids.json').read_text())
    else:
        path = root/'Omni3D-Bench'/'annotations.json'
        items = json.loads(path.read_text())['questions']
        population = sorted(str(row['question_index']) for row in items)
        if len(set(population)) != len(population):
            raise ValueError('Duplicate question_index')
        ids = sorted(random.Random(42).sample(population, 100))
    if len(ids) != len(set(ids)) or len(ids) != 100:
        raise ValueError('Expected 100 unique question IDs')
    return ids


def config(bench, mode, seed, ids):
    if mode not in MODES:
        raise ValueError(mode)
    cfg = json.loads((ROOT/'dataset.json').read_text())
    cfg.update(benchmark=bench, sample_ids=ids, decode_seed=seed, mac_seed=seed,
               controller_mode='memory_controller' if mode in VARIANTS else mode,
               enable_planning=mode != 'notool')
    if mode == 'notool':
        cfg['tools_to_use'] = []
    cfg.pop("mac_variant", None)
    if mode in VARIANTS:
        cfg["mac_variant"] = mode
    return cfg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('bench', choices=('omni3d','osibench'))
    ap.add_argument('--data', type=Path, default=Path('data'))
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    ids = ids_for(args.bench, args.data)
    args.out.mkdir(parents=True, exist_ok=True)
    for mode in MODES:
        for seed in (42,43,44):
            dest = args.out/f'{args.bench}-{mode}-{seed}.json'
            cfg = config(args.bench,mode,seed,ids)
            if dest.exists():
                if json.loads(dest.read_text()) != cfg:
                    raise ValueError(f'Config already exists and differs: {dest}')
            else:
                dest.write_text(json.dumps(cfg,indent=2)+'\n')


if __name__ == '__main__':
    main()
