"""Independently recount and review the dataset written by generate_dataset.py.

Run:  python check_dataset.py [dataset_dir]      (default: dataset)

Never trusts stored verdicts: every row is re-graded with maze.verify_path and every grid is
re-generated from its seed. Exit 1 if anything disagrees with summary.json.
Also reports what the verifier cannot see: duplicates and overlap with training mazes.
"""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from maze import generate_maze, verify_path
from maze_policy import TRAIN_MAZES, TRAIN_SEED, TRAIN_SIZES, TRAIN_WALL_DENSITY


def load(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else 'dataset')
    summary = json.loads((folder / 'summary.json').read_text(encoding='utf-8'))
    passed, rejected = load(folder / 'passed.jsonl'), load(folder / 'rejected.jsonl')
    problems = []

    for name, rows, want in (('passed', passed, 'PASS'), ('rejected', rejected, 'FAIL')):
        for row in rows:
            tag = f"{name} seed={row['maze_seed']} trial={row['trial']}"
            size = summary['sizes'][(row['maze_seed'] - summary['seed']) % len(summary['sizes'])]
            if row['grid'] != generate_maze(size, seed=row['maze_seed'], wall_density=summary['wall_density']):
                problems.append(f'{tag}: grid does not match its seed')
            result = verify_path(row['grid'], row['response'])
            if result['verdict'] != want:
                problems.append(f"{tag}: re-graded {result['verdict']}, file says {want}")
            if {k: row.get(k) for k in result} != result:
                problems.append(f'{tag}: stored verifier fields differ from re-grade')

    by_maze = defaultdict(set)
    for row in passed + rejected:
        by_maze[row['maze_seed']].add('PASS' if row in passed else 'FAIL')
    # Duplicate PASS answers are counted in 'passed' but not exported (generate_dataset.py).
    dropped = summary.get('duplicate_passes_dropped', 0)
    all_passes = len(passed) + dropped
    recount = {
        'sampled': all_passes + len(rejected),
        'passed': all_passes,
        'passed_exported': len(passed),
        'rejected': len(rejected),
        'pass_rate': all_passes / (all_passes + len(rejected)),
        'mazes_sampled': len(by_maze),
        'mazes_with_both_verdicts': sum(len(v) == 2 for v in by_maze.values()),
        'rejection_reasons': dict(sorted(Counter(r['reason'] for r in rejected).items())),
    }
    for key, value in recount.items():
        if key == 'passed_exported' and key not in summary:
            continue  # older summaries did not record it
        if summary[key] != value:
            problems.append(f'summary.{key} = {summary[key]!r}, recount = {value!r}')

    train = {tuple(generate_maze(TRAIN_SIZES[i % len(TRAIN_SIZES)], seed=TRAIN_SEED + i,
                                 wall_density=TRAIN_WALL_DENSITY)) for i in range(TRAIN_MAZES)}
    eval_grids = {tuple(r['grid']) for r in passed + rejected}
    expected_used = len(train - eval_grids)
    if summary['training']['mazes_used'] != expected_used:
        problems.append(f"summary.training.mazes_used = {summary['training']['mazes_used']}, expected {expected_used}")
    pairs = Counter((tuple(r['grid']), r['response']) for r in passed)
    review = {
        'recount': recount,
        'unique_pass_pairs': len(pairs),
        'duplicate_pass_rows': sum(n - 1 for n in pairs.values()),
        'mazes_with_at_least_one_pass': len({tuple(r['grid']) for r in passed}),
        # train_policy skips these grids, so they never leak; a non-zero value only means fewer training mazes.
        'eval_mazes_skipped_from_training': len(eval_grids & train),
        'mazes_never_solved': sorted(s for s, v in by_maze.items() if v == {'FAIL'}),
    }
    if review['duplicate_pass_rows']:
        problems.append(f"passed.jsonl has {review['duplicate_pass_rows']} duplicate (maze, answer) rows")
    print(json.dumps(review, indent=2))
    print('\n'.join(problems) if problems else 'CHECK PASS: every row re-graded, summary matches recount')
    return 1 if problems else 0


if __name__ == '__main__':
    raise SystemExit(main())
