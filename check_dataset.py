"""Review the generated datasets for problems the verifier cannot see.

Run:  python check_dataset.py

Reads only dataset/*/attempts.jsonl (raw model outputs) and re-grades them with maze.verify_path.
Reports per run:
  - PASS count, and how many PASS rows are exact duplicates (same maze + same answer)
  - PASS rows whose maze is identical to a few-shot example in the prompt (copied, not solved)
  - "near misses": FAILs that would PASS after a lenient cleanup (strip / uppercase / keep only UDLR).
    These show what the strict format rule costs; they are NOT added to the dataset.
"""
import json
import re
from pathlib import Path

from maze import verify_path

ROOT = Path(__file__).resolve().parent


def few_shot_mazes(messages):
    """Mazes shown in the prompt as solved examples (every user turn except the last)."""
    users = [m['content'] for m in messages if m['role'] == 'user']
    return {tuple(u.split('\n')) for u in users[:-1]}


def lenient(raw):
    yield 'strip', raw.strip()
    yield 'strip+upper', raw.strip().upper()
    yield 'keep only UDLR', re.sub(r'[^UDLR]', '', raw.upper())


def check(folder):
    rows = [json.loads(line) for line in (folder / 'attempts.jsonl').read_text(encoding='utf-8').splitlines()]
    ok = [r for r in rows if r['status'] == 'OK']
    passed = [r for r in ok if verify_path(r['maze'], r['raw_output'])['verdict'] == 'PASS']
    pairs = {(tuple(r['maze']), r['raw_output']) for r in passed}
    copied = [r for r in passed if tuple(r['maze']) in few_shot_mazes(r['messages'])]
    clean = [r for r in passed if r not in copied]
    clean_pairs = {(tuple(r['maze']), r['raw_output']) for r in clean}
    near = {}
    for r in ok:
        if r in passed:
            continue
        for name, cleaned in lenient(r['raw_output']):
            if cleaned and verify_path(r['maze'], cleaned)['verdict'] == 'PASS':
                near.setdefault(name, []).append(r['id'])
                break
    return dict(run=folder.name, attempts=len(rows), model_responses=len(ok), pass_count=len(passed),
                unique_pass_pairs=len(pairs), pass_copied_from_few_shot=len(copied),
                pass_not_copied=len(clean), unique_pass_not_copied=len(clean_pairs),
                near_miss_by_cleanup={k: len(v) for k, v in near.items()},
                copied_ids=[r['id'] for r in copied], near_miss_ids=near)


def main():
    results = [check(f) for f in sorted((ROOT / 'dataset').iterdir()) if (f / 'attempts.jsonl').exists()]
    for r in results:
        print(json.dumps(r, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
