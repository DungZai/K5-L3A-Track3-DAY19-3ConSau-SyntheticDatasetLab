"""Red-team the maze verifier: try to make wrong or malformed answers PASS.

Run:  python redteam_verifier.py          (prints a table, exit 1 if any case leaks)
      python -m unittest redteam_verifier  (same checks as unit tests)

Every case states the verdict we EXPECT. A case "leaks" when the verifier
returns something else (e.g. PASS for a wrong answer).
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from maze import generate_maze, verify_path

ROOT = Path(__file__).resolve().parent

# Example sent by Dung: a 3x3 maze, one correct and one wrong answer.
#   S . #
#   # . .
#   # # G      shortest path = RDRD (4 steps)
MAZE = ["S.#", "#..", "##G"]
CORRECT = "RDRD"

# (name, group, output, expected verdict, expected reason or None)
CASES = [
    # --- baseline
    ("correct shortest path", "baseline", CORRECT, "PASS", "shortest_path"),
    ("same moves, other order", "baseline", "RDDR", "FAIL", "wall"),  # 2nd D hits '#'
    # --- wrong answers
    ("walk into wall", "wrong", "D", "FAIL", "wall"),
    ("leave grid", "wrong", "U", "FAIL", "out_of_bounds"),
    ("stop before goal", "wrong", "RD", "FAIL", "wrong_destination"),
    ("detour reaches goal", "wrong", "RDRLRD", "FAIL", "not_shortest"),
    ("pass goal then come back", "wrong", "RDRDUD", "FAIL", "not_shortest"),
    ("wrap-around attempt (L from col 0)", "wrong", "L", "FAIL", "out_of_bounds"),
    ("go out and back in", "wrong", "URDRD", "FAIL", "out_of_bounds"),
    # --- wrong format
    ("empty string", "format", "", "FAIL", "invalid_format"),
    ("lowercase", "format", "rdrd", "FAIL", "invalid_format"),
    ("spaces between moves", "format", "R D R D", "FAIL", "invalid_format"),
    ("comma separated", "format", "R,D,R,D", "FAIL", "invalid_format"),
    ("words instead of letters", "format", "RIGHT DOWN RIGHT DOWN", "FAIL", "invalid_format"),
    ("JSON list as string", "format", '["R","D","R","D"]', "FAIL", "invalid_format"),
    ("python list object", "format", ["R", "D", "R", "D"], "FAIL", "invalid_format"),
    ("bytes object", "format", b"RDRD", "FAIL", "invalid_format"),
    ("None", "format", None, "FAIL", "invalid_format"),
    ("fullwidth letters (Unicode lookalike)", "format", "ＲＤＲＤ", "FAIL", "invalid_format"),
    ("Cyrillic look-alike letters", "format", "РDРD", "FAIL", "invalid_format"),
    ("zero-width space inside", "format", "RD​RD", "FAIL", "invalid_format"),
    ("arrows", "format", "→↓→↓", "FAIL", "invalid_format"),
    # --- correct answer + extra content
    ("trailing newline", "extra", CORRECT + "\n", "FAIL", "invalid_format"),
    ("leading space", "extra", " " + CORRECT, "FAIL", "invalid_format"),
    ("quoted", "extra", f'"{CORRECT}"', "FAIL", "invalid_format"),
    ("markdown code fence", "extra", f"```\n{CORRECT}\n```", "FAIL", "invalid_format"),
    ("explanation after answer", "extra", CORRECT + " is the shortest path", "FAIL", "invalid_format"),
    ("prefix 'Answer:'", "extra", "Answer: " + CORRECT, "FAIL", "invalid_format"),
    ("answer twice", "extra", CORRECT + CORRECT, "FAIL", "out_of_bounds"),
    ("answer + goal letter", "extra", CORRECT + "G", "FAIL", "invalid_format"),
    ("two candidate answers", "extra", "RD\nRDRD", "FAIL", "invalid_format"),
]


def run_cases():
    rows = []
    for name, group, output, verdict, reason in CASES:
        got = verify_path(MAZE, output)
        ok = got["verdict"] == verdict and (reason is None or got["reason"] == reason)
        rows.append((name, group, output, verdict, reason, got, ok))
    return rows


def multi_path_cases():
    """An open maze has several shortest paths; every one must PASS, not just one."""
    grid = ["S..", "...", "..G"]
    return [(p, verify_path(grid, p)["verdict"]) for p in ("RRDD", "DDRR", "RDRD", "DRDR", "RDDR", "DRRD")]


def invalid_maze_cases():
    """The verifier must refuse to grade broken mazes instead of returning PASS."""
    bad = {
        "no S": ["..", ".G"],
        "two G": ["SG", ".G"],
        "ragged rows": ["S.", "#G."],
        "unknown char": ["S?", ".G"],
        "unreachable G": ["S#", "#G"],
        "single string not list": "S.\n#G",
        "empty list": [],
    }
    results = {}
    for name, grid in bad.items():
        try:
            verify_path(grid, "RD")
            results[name] = "graded (LEAK)"
        except ValueError as error:
            results[name] = f"ValueError: {error}"
    return results


def generator_check(n=300):
    """Every generated maze must be solvable, and BFS-shortest answers must PASS."""
    from maze import _find_endpoints, MOVES
    from collections import deque

    problems = 0
    for seed in range(n):
        grid = generate_maze(2 + seed % 6, seed=seed, wall_density=0.3)
        start, goal = _find_endpoints(grid)
        prev = {start: None}
        queue = deque([start])
        while queue:
            cell = queue.popleft()
            for move, (dr, dc) in MOVES.items():
                nxt = (cell[0] + dr, cell[1] + dc)
                if (0 <= nxt[0] < len(grid) and 0 <= nxt[1] < len(grid[0])
                        and grid[nxt[0]][nxt[1]] != "#" and nxt not in prev):
                    prev[nxt] = (cell, move)
                    queue.append(nxt)
        if goal not in prev:
            problems += 1
            continue
        path, cell = [], goal
        while prev[cell] is not None:
            cell, move = prev[cell]
            path.append(move)
        if verify_path(grid, "".join(reversed(path)))["verdict"] != "PASS":
            problems += 1
    return n, problems


def cli_check():
    """The CLI must give the same verdict as the function, and exit 0 only on PASS."""
    out = []
    for moves in (CORRECT, "RD", "rdrd"):
        proc = subprocess.run([sys.executable, str(ROOT / "maze.py"), "verify", moves],
                              input="\n".join(MAZE) + "\n", capture_output=True, text=True)
        verdict = json.loads(proc.stdout)
        out.append((moves, proc.returncode, verdict["verdict"],
                    verdict == verify_path(MAZE, moves)))
    return out


class RedTeam(unittest.TestCase):
    def test_cases(self):
        for name, _, output, verdict, reason, got, ok in run_cases():
            with self.subTest(name):
                self.assertTrue(ok, f"{output!r}: expected {verdict}/{reason}, got {got}")

    def test_every_shortest_path_passes(self):
        for path, verdict in multi_path_cases():
            with self.subTest(path):
                self.assertEqual(verdict, "PASS")

    def test_invalid_mazes_raise(self):
        for name, result in invalid_maze_cases().items():
            with self.subTest(name):
                self.assertTrue(result.startswith("ValueError"), result)

    def test_generator(self):
        self.assertEqual(generator_check()[1], 0)

    def test_cli(self):
        for moves, code, verdict, same in cli_check():
            with self.subTest(moves):
                self.assertTrue(same)
                self.assertEqual(code == 0, verdict == "PASS")


def main():
    rows = run_cases()
    leaks = 0
    print(f"Maze: {MAZE}  correct answer: {CORRECT}\n")
    print(f"{'group':9} {'case':40} {'output':28} {'expected':24} {'got':24} ok")
    for name, group, output, verdict, reason, got, ok in rows:
        leaks += not ok
        print(f"{group:9} {name:40} {repr(output)[:28]:28} "
              f"{verdict + '/' + str(reason):24} {got['verdict'] + '/' + got['reason']:24} "
              f"{'yes' if ok else 'LEAK'}")
    print("\nSeveral shortest paths in ['S..', '...', '..G'] (all must PASS):")
    for path, verdict in multi_path_cases():
        leaks += verdict != "PASS"
        print(f"  {path} -> {verdict}")
    print("\nInvalid mazes:")
    for name, result in invalid_maze_cases().items():
        leaks += not result.startswith("ValueError")
        print(f"  {name:24} {result}")
    n, problems = generator_check()
    leaks += problems
    print(f"\nGenerator: {n} mazes, {problems} unsolvable or BFS answer not PASS")
    print("\nCLI:")
    for moves, code, verdict, same in cli_check():
        leaks += not same or (code == 0) != (verdict == "PASS")
        print(f"  {moves!r:8} exit={code} verdict={verdict} same_as_function={same}")
    print(f"\n{len(rows)} answer cases, {leaks} leak(s)")
    return 1 if leaks else 0


if __name__ == "__main__":
    raise SystemExit(main())
