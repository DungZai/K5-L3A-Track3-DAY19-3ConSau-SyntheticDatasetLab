"""Generate model attempts, filter with maze.verify_path, and audit saved artifacts."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

from maze import generate_maze, verify_path

ROOT = Path(__file__).resolve().parent
MODEL = 'qwen2.5-0.5b-instruct-q4_k_m'
SYSTEM = ('Solve the maze. S is start, G is goal, # is a wall, . is open. '
          'Find a shortest path from S to G. U=up, D=down, L=left, R=right. '
          'Return ONLY the uppercase move string, without spaces, quotes or explanation.')


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n'


def jsonl(rows):
    return ''.join(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n' for row in rows)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def digests(path):
    """Hashes of the file as LF and as CRLF: git core.autocrlf may rewrite line endings on checkout."""
    data = path.read_bytes()
    lf = data.replace(b'\r\n', b'\n')
    return {hashlib.sha256(v).hexdigest() for v in (data, lf, lf.replace(b'\n', b'\r\n'))}


def derive(records, fail_limit):
    """Regrade raw outputs; never trust persisted verdicts for counts or exports."""
    passed, failed, errors = [], [], []
    for row in records:
        if row['status'] == 'ERROR':
            if row.get('verification') is not None:
                raise ValueError('ERROR must not have a verifier verdict')
            errors.append(row)
            continue
        if row['status'] != 'OK':
            raise ValueError('Unknown attempt status')
        verdict = verify_path(row['maze'], row['raw_output'])
        if verdict != row['verification']:
            raise ValueError(f"Verifier mismatch: {row['id']}")
        (passed if verdict['verdict'] == 'PASS' else failed).append(row)
    total = len(records)
    stats = dict(attempts=total, model_responses=len(passed) + len(failed),
                 pass_count=len(passed), fail_count=len(failed), error_count=len(errors),
                 pass_rate=len(passed) / (len(passed) + len(failed)) if passed or failed else None,
                 fail_reasons=dict(sorted(Counter(r['verification']['reason'] for r in failed).items())),
                 unique_pass_mazes=len({tuple(r['maze']) for r in passed}),
                 unique_pass_pairs=len({(tuple(r['maze']), r['raw_output']) for r in passed}))
    # Prefer distinct failure reasons, then fill remaining slots in original order.
    examples, seen = [], set()
    for row in failed:
        reason = row['verification']['reason']
        if reason not in seen and len(examples) < fail_limit:
            examples.append(row)
            seen.add(reason)
    ids = {r['id'] for r in examples}
    examples.extend(r for r in failed if r['id'] not in ids)
    return {'pass.jsonl': jsonl(passed), 'fail_samples.jsonl': jsonl(examples[:fail_limit]),
            'stats.json': encode(stats)}


def audit(folder):
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    for name, expected in manifest['sha256'].items():
        if expected not in digests(folder / name):
            raise ValueError(f'Artifact hash mismatch: {name}')
    for name, expected in manifest['source_sha256'].items():
        if expected not in digests(ROOT / name):
            if name == 'maze.py':
                raise ValueError(f'Verifier source hash mismatch: {name}')
            print(f'NOTE: {name} has changed since this run; rechecking using current code.')
    records = [json.loads(line) for line in (folder / 'attempts.jsonl').read_text(encoding='utf-8').splitlines()]
    cfg = manifest['config']
    expected_count = cfg['mazes'] * cfg['rounds']
    if len(records) != expected_count:
        raise ValueError('Attempt count mismatch')
    for index, row in enumerate(records):
        maze_index, turn = divmod(index, cfg['rounds'])
        maze_seed = cfg['seed'] + maze_index
        size = cfg['sizes'][maze_index % len(cfg['sizes'])]
        grid = generate_maze(size, seed=maze_seed, wall_density=cfg['wall_density'])
        if (row['id'] != f'{maze_index:04d}-{turn:02d}' or row['maze'] != grid
                or row['maze_seed'] != maze_seed or row['sampling_seed'] != cfg['seed'] + index
                or row['messages'] != messages(grid, cfg.get('few_shot', False))):
            raise ValueError(f'Attempt configuration mismatch: {index}')
        if row['status'] == 'OK' and row['raw_output'] != row['response']['choices'][0]['message']['content']:
            raise ValueError('Raw response mismatch')
    for name, expected in derive(records, cfg['fail_samples']).items():
        if (folder / name).read_text(encoding='utf-8') != expected:
            raise ValueError(f'Recomputed artifact mismatch: {name}')
    print(f'AUDIT PASS: {folder} ({len(records)} attempts)')
    print((folder / 'stats.json').read_text(encoding='utf-8'))


def messages(grid, few_shot=False):
    result = [{'role': 'system', 'content': SYSTEM}]
    if few_shot:
        for example, answer in [('S.\n#G', 'RD'), ('G#\n.S', 'LU'),
                                ('.S\nG#', 'LD'), ('#G\nS.', 'RU')]:
            result.extend([{'role': 'user', 'content': example},
                           {'role': 'assistant', 'content': answer}])
    return result + [{'role': 'user', 'content': '\n'.join(grid)}]


def run(args):
    if args.mazes < 1 or args.rounds < 1 or args.fail_samples < 0 or args.max_tokens < 1:
        raise ValueError('mazes, rounds, max-tokens must be positive; fail-samples must be nonnegative')
    if any(size < 2 for size in args.sizes) or not 0 <= args.wall_density <= 1:
        raise ValueError('sizes must be >=2 and wall-density must be in [0,1]')
    args.out.mkdir(parents=True, exist_ok=False)
    config = {key: value for key, value in vars(args).items() if key not in ('out', 'command')}
    started = datetime.now(timezone.utc).isoformat()
    records = []
    with (args.out / 'attempts.jsonl').open('w', encoding='utf-8', newline='\n') as stream:
        for maze_index in range(args.mazes):
            maze_seed = args.seed + maze_index
            grid = generate_maze(args.sizes[maze_index % len(args.sizes)], seed=maze_seed,
                                 wall_density=args.wall_density)
            for turn in range(args.rounds):
                sample_seed = args.seed + len(records)
                row = dict(id=f'{maze_index:04d}-{turn:02d}', maze_seed=maze_seed,
                           sampling_seed=sample_seed, maze=grid, messages=messages(grid, args.few_shot))
                payload = dict(model=args.model, messages=row['messages'], temperature=args.temperature,
                               seed=sample_seed, max_tokens=args.max_tokens, stream=False)
                request = urllib.request.Request(args.endpoint, data=json.dumps(payload).encode(),
                                                 headers={'Content-Type': 'application/json'})
                clock = time.monotonic()
                try:
                    with urllib.request.urlopen(request, timeout=args.timeout) as response:
                        data = json.load(response)
                    raw = data['choices'][0]['message']['content']
                    if not isinstance(raw, str):
                        raise ValueError('Missing text content')
                    row.update(status='OK', raw_output=raw, response=data,
                               verification=verify_path(grid, raw))
                except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
                    row.update(status='ERROR', error=f'{type(error).__name__}: {error}', verification=None)
                row['elapsed_seconds'] = round(time.monotonic() - clock, 3)
                stream.write(jsonl([row]))
                stream.flush()
                records.append(row)
                print(row['id'], row.get('verification') or row.get('error'), flush=True)
    for name, content in derive(records, args.fail_samples).items():
        (args.out / name).write_text(content, encoding='utf-8', newline='\n')
    provenance = ROOT / '.local' / 'provenance.json'
    manifest = dict(config=config, started_utc=started,
                    finished_utc=datetime.now(timezone.utc).isoformat(),
                    provenance=json.loads(provenance.read_text()) if provenance.exists() else None,
                    source_sha256={name: digest(ROOT / name) for name in ('maze.py', 'run_dataset.py')},
                    sha256={name: digest(args.out / name) for name in
                            ('attempts.jsonl', 'pass.jsonl', 'fail_samples.jsonl', 'stats.json')})
    (args.out / 'manifest.json').write_text(encode(manifest), encoding='utf-8', newline='\n')
    audit(args.out)
    return 1 if all(r['status'] == 'ERROR' for r in records) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    generate = commands.add_parser('run')
    generate.add_argument('--out', type=Path, default=Path('dataset/qwen_run'))
    generate.add_argument('--endpoint', default='http://127.0.0.1:8080/v1/chat/completions')
    generate.add_argument('--model', default=MODEL)
    generate.add_argument('--mazes', type=int, default=12)
    generate.add_argument('--rounds', type=int, default=3)
    generate.add_argument('--sizes', type=int, nargs='+', default=[2, 3, 4, 5])
    generate.add_argument('--seed', type=int, default=1900)
    generate.add_argument('--wall-density', type=float, default=0.3)
    generate.add_argument('--temperature', type=float, default=0.7)
    generate.add_argument('--max-tokens', type=int, default=64)
    generate.add_argument('--timeout', type=float, default=120)
    generate.add_argument('--fail-samples', type=int, default=5)
    generate.add_argument('--few-shot', action='store_true', help='Include four fixed solved examples.')
    check = commands.add_parser('audit')
    check.add_argument('folder', type=Path)
    args = parser.parse_args()
    try:
        return run(args) if args.command == 'run' else audit(args.folder)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f'Error: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
