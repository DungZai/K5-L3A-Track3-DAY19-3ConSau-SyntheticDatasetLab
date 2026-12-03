"""Generate solvable mazes and grade shortest paths from model responses."""

import argparse
from collections import deque
from collections.abc import Sequence
import json
from pathlib import Path
import random
import sys


MOVES = {
    "U": (-1, 0),
    "D": (1, 0),
    "L": (0, -1),
    "R": (0, 1),
}
Position = tuple[int, int]


def _shortest_distance(
    grid: Sequence[Sequence[str]], start: Position, goal: Position
) -> int | None:
    height, width = len(grid), len(grid[0])
    queue = deque([(start, 0)])
    visited = {start}

    while queue:
        (row, col), distance = queue.popleft()
        if (row, col) == goal:
            return distance

        for dr, dc in MOVES.values():
            next_row, next_col = row + dr, col + dc
            position = (next_row, next_col)
            if (
                0 <= next_row < height
                and 0 <= next_col < width
                and grid[next_row][next_col] != "#"
                and position not in visited
            ):
                visited.add(position)
                queue.append((position, distance + 1))

    return None


def generate_maze(
    size: int = 5, *, seed: int | None = None, wall_density: float = 0.3
) -> list[str]:
    """Return a solvable square maze as row strings. Wall density is a target."""
    if not isinstance(size, int) or size < 2:
        raise ValueError("Size must be an integer of at least 2.")
    if not 0 <= wall_density <= 1:
        raise ValueError("Wall density must be between 0 and 1.")

    rng = random.Random(seed)
    grid = [["."] * size for _ in range(size)]
    cells = [(row, col) for row in range(size) for col in range(size)]
    start = rng.choice(cells)
    min_separation = max(2, size - 1)
    possible_goals = [
        (row, col)
        for row, col in cells
        if abs(row - start[0]) + abs(col - start[1]) >= min_separation
    ]
    goal = rng.choice(possible_goals)
    grid[start[0]][start[1]] = "S"
    grid[goal[0]][goal[1]] = "G"

    candidates = [(row, col) for row, col in cells if grid[row][col] == "."]
    rng.shuffle(candidates)
    remaining_walls = round(wall_density * len(candidates))
    for row, col in candidates:
        if remaining_walls == 0:
            break
        grid[row][col] = "#"
        if _shortest_distance(grid, start, goal) is None:
            grid[row][col] = "."
        else:
            remaining_walls -= 1

    return ["".join(row) for row in grid]


def _find_endpoints(grid: Sequence[str]) -> tuple[Position, Position]:
    if (
        not isinstance(grid, Sequence)
        or isinstance(grid, str)
        or not grid
        or not isinstance(grid[0], str)
    ):
        raise ValueError("Maze must be a non-empty sequence of row strings.")

    width = len(grid[0])
    endpoints: dict[str, list[Position]] = {"S": [], "G": []}
    for row, line in enumerate(grid):
        if not isinstance(line, str) or not width or len(line) != width:
            raise ValueError("Maze must be rectangular and have non-empty rows.")
        for col, cell in enumerate(line):
            if cell not in ".#SG":
                raise ValueError("Maze must contain only ., #, S and G.")
            if cell in endpoints:
                endpoints[cell].append((row, col))

    if len(endpoints["S"]) != 1 or len(endpoints["G"]) != 1:
        raise ValueError("Maze must contain exactly one S and one G.")
    return endpoints["S"][0], endpoints["G"][0]


def verify_path(grid: Sequence[str], output: object) -> dict[str, str | int]:
    """Grade a raw response containing only U, D, L and R. Raise for invalid mazes."""
    start, goal = _find_endpoints(grid)
    shortest = _shortest_distance(grid, start, goal)
    if shortest is None:
        raise ValueError("Maze has no route from S to G.")

    if not isinstance(output, str) or not output or any(move not in MOVES for move in output):
        return {"verdict": "FAIL", "reason": "invalid_format", "shortest_steps": shortest}

    height, width = len(grid), len(grid[0])
    row, col = start
    for step, move in enumerate(output, start=1):
        dr, dc = MOVES[move]
        row, col = row + dr, col + dc
        if not (0 <= row < height and 0 <= col < width):
            return {
                "verdict": "FAIL",
                "reason": "out_of_bounds",
                "step": step,
                "shortest_steps": shortest,
            }
        if grid[row][col] == "#":
            return {"verdict": "FAIL", "reason": "wall", "step": step, "shortest_steps": shortest}

    result: dict[str, str | int] = {"steps": len(output), "shortest_steps": shortest}
    if (row, col) != goal:
        return {"verdict": "FAIL", "reason": "wrong_destination", **result}
    if len(output) != shortest:
        return {"verdict": "FAIL", "reason": "not_shortest", **result}
    return {"verdict": "PASS", "reason": "shortest_path", **result}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("generate", help="Print a solvable maze, one row per line.")
    generate.add_argument("--size", type=int, default=5)
    generate.add_argument("--seed", type=int)
    generate.add_argument("--wall-density", type=float, default=0.3)

    verify = commands.add_parser("verify", help="Grade a path and print a JSON verdict.")
    verify.add_argument("moves", help="A string of uppercase U, D, L and R moves.")
    verify.add_argument("--maze", type=Path, help="Read maze rows from a file (defaults to stdin).")
    args = parser.parse_args()

    try:
        if args.command == "generate":
            grid = generate_maze(args.size, seed=args.seed, wall_density=args.wall_density)
            print("\n".join(grid))
            return 0

        source = sys.stdin.read() if args.maze is None else args.maze.read_text(encoding="utf-8-sig")
        grid = source.removeprefix("\ufeff").splitlines()
        result = verify_path(grid, args.moves)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(json.dumps(result))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
