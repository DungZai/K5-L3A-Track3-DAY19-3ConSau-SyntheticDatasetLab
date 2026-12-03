"""A probabilistic maze policy that learns from shortest moves on training mazes."""

from collections import Counter, defaultdict, deque
import random

from maze import MOVES, Position, generate_maze


MODEL_NAME = "tabular_maze_policy_v1"
TRAIN_SEED = 10_000
TRAIN_MAZES = 500
TRAIN_SIZES = (4, 5, 6)
TRAIN_WALL_DENSITY = 0.35
Observation = tuple[int, int, tuple[str, ...]]
Policy = dict[Observation, Counter[str]]


def _goal(grid: list[str]) -> Position:
    return next((row, line.index("G")) for row, line in enumerate(grid) if "G" in line)


def _neighbors(grid: list[str], cell: Position) -> dict[str, Position]:
    neighbors = {}
    for move, (dr, dc) in MOVES.items():
        row, col = cell[0] + dr, cell[1] + dc
        if 0 <= row < len(grid) and 0 <= col < len(grid[0]) and grid[row][col] != "#":
            neighbors[move] = (row, col)
    return neighbors


def _observation(cell: Position, goal: Position, neighbors: dict[str, Position]) -> Observation:
    dr, dc = goal[0] - cell[0], goal[1] - cell[1]
    return ((dr > 0) - (dr < 0), (dc > 0) - (dc < 0), tuple(neighbors))


def _distances(grid: list[str], goal: Position) -> dict[Position, int]:
    """Reverse BFS supplies labels during training."""
    distances = {goal: 0}
    queue = deque([goal])
    while queue:
        cell = queue.popleft()
        for neighbor in _neighbors(grid, cell).values():
            if neighbor not in distances:
                distances[neighbor] = distances[cell] + 1
                queue.append(neighbor)
    return distances


def train_policy(held_out: set[tuple[str, ...]]) -> tuple[Policy, int]:
    """Count shortest moves by observation, skipping held-out and duplicate grids."""
    examples: Policy = defaultdict(Counter)
    seen = set(held_out)
    trained = 0
    for offset in range(TRAIN_MAZES):
        grid = generate_maze(
            TRAIN_SIZES[offset % len(TRAIN_SIZES)],
            seed=TRAIN_SEED + offset,
            wall_density=TRAIN_WALL_DENSITY,
        )
        key = tuple(grid)
        if key in seen:
            continue
        seen.add(key)
        trained += 1

        goal = _goal(grid)
        distances = _distances(grid, goal)
        for cell, distance in distances.items():
            if distance == 0:
                continue
            neighbors = _neighbors(grid, cell)
            best_moves = [move for move, neighbor in neighbors.items() if distances[neighbor] < distance]
            examples[_observation(cell, goal, neighbors)].update(best_moves)
    return examples, trained


def sample_path(policy: Policy, grid: list[str], seed: int) -> str:
    """Sample a route from the learned move counts and legal adjacent cells."""
    rng = random.Random(seed)
    cell = next((row, line.index("S")) for row, line in enumerate(grid) if "S" in line)
    goal = _goal(grid)
    route = []
    for _ in range(2 * len(grid) * len(grid[0])):
        if cell == goal:
            break
        neighbors = _neighbors(grid, cell)
        counts = policy.get(_observation(cell, goal, neighbors), {})
        weights = [counts.get(move, 0) + 1 for move in neighbors]
        move = rng.choices(list(neighbors), weights=weights)[0]
        route.append(move)
        cell = neighbors[move]
    return "".join(route)
