"""Generate, grade and export maze samples from a trained local policy."""

import argparse
from collections import Counter
import json
from pathlib import Path
import random
from uuid import uuid4

from maze import generate_maze, verify_path
from maze_policy import (
    MODEL_NAME,
    TRAIN_MAZES,
    TRAIN_SEED,
    TRAIN_SIZES,
    TRAIN_WALL_DENSITY,
    sample_path,
    train_policy,
)


def collect_dataset(args: argparse.Namespace) -> dict:
    if args.output.exists():
        raise FileExistsError(args.output)

    tasks = [
        (
            args.seed + index,
            generate_maze(
                args.sizes[index % len(args.sizes)],
                seed=args.seed + index,
                wall_density=args.wall_density,
            ),
        )
        for index in range(args.mazes)
    ]
    evaluation_grids = {tuple(grid) for _, grid in tasks}
    policy, training_count = train_policy(evaluation_grids)
    rng = random.Random(args.seed)
    counts = Counter()
    rejected_reasons = Counter()
    mixed_tasks = 0
    exported_pairs = set()  # (grid, response) already written to passed.jsonl
    duplicates_dropped = 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    files = ("passed.jsonl", "rejected.jsonl", "summary.json")
    folder = args.output.parent / f".maze-dataset-{uuid4().hex}"
    folder.mkdir()
    try:
        with (
            (folder / "passed.jsonl").open("w", encoding="utf-8", newline="\n") as passed,
            (folder / "rejected.jsonl").open("w", encoding="utf-8", newline="\n") as rejected,
        ):
            for maze_seed, grid in tasks:
                verdicts = set()
                for trial in range(1, args.trials + 1):
                    sample_seed = rng.randrange(2**31)
                    output = sample_path(policy, grid, sample_seed)
                    result = verify_path(grid, output)
                    verdict = result["verdict"]
                    record = {
                        "model": MODEL_NAME,
                        "maze_seed": maze_seed,
                        "size": len(grid),
                        "grid": grid,
                        "trial": trial,
                        "sample_seed": sample_seed,
                        "response": output,
                        **result,
                    }
                    # Count every attempt, but export each PASS answer for a maze only once.
                    pair = (tuple(grid), output)
                    if verdict == "PASS" and pair in exported_pairs:
                        duplicates_dropped += 1
                    else:
                        exported_pairs.add(pair)
                        target = passed if verdict == "PASS" else rejected
                        target.write(json.dumps(record) + "\n")
                    counts[verdict] += 1
                    verdicts.add(verdict)
                    if verdict == "FAIL":
                        rejected_reasons[result["reason"]] += 1
                mixed_tasks += len(verdicts) == 2

        sampled = counts["PASS"] + counts["FAIL"]
        summary = {
            "model": MODEL_NAME,
            "training": {
                "seed": TRAIN_SEED,
                "mazes_generated": TRAIN_MAZES,
                "mazes_used": training_count,
                "sizes": list(TRAIN_SIZES),
                "wall_density": TRAIN_WALL_DENSITY,
            },
            "seed": args.seed,
            "sizes": args.sizes,
            "wall_density": args.wall_density,
            "mazes_sampled": len(tasks),
            "distinct_mazes": len(evaluation_grids),
            "trials_per_maze": args.trials,
            "sampled": sampled,
            "passed": counts["PASS"],
            "rejected": counts["FAIL"],
            "pass_rate": counts["PASS"] / sampled,
            "passed_exported": counts["PASS"] - duplicates_dropped,
            "duplicate_passes_dropped": duplicates_dropped,
            "mazes_with_both_verdicts": mixed_tasks,
            "rejection_reasons": dict(sorted(rejected_reasons.items())),
        }
        (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
        folder.rename(args.output)
    finally:
        if folder.exists():
            for name in files:
                (folder / name).unlink(missing_ok=True)
            folder.rmdir()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mazes", type=int, default=12)
    parser.add_argument("--trials", type=int, default=4, help="Number of routes per maze.")
    parser.add_argument("--sizes", type=int, nargs="+", default=[4, 5], help="Cycle through these maze sizes.")
    parser.add_argument("--seed", type=int, default=19)
    parser.add_argument("--wall-density", type=float, default=0.35)
    parser.add_argument("--output", type=Path, default=Path("dataset"), help="New output directory.")
    args = parser.parse_args()

    if args.mazes < 1 or args.trials < 1 or min(args.sizes) < 2:
        parser.error("Use positive maze and trial counts and sizes of at least 2.")
    if not 0 <= args.wall_density <= 1:
        parser.error("Wall density must be in [0, 1].")

    try:
        summary = collect_dataset(args)
    except FileExistsError:
        parser.error(f"Output {args.output} already exists. Choose a new --output directory.")
    except OSError as error:
        parser.error(str(error))

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
