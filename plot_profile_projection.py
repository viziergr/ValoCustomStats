#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any

try:
    import matplotlib.pyplot as plt
except ImportError as exc:  # pragma: no cover
    raise SystemExit("matplotlib n'est pas installe. Installe-le avec: pip install matplotlib") from exc

from ml_match_analysis import aggregate_player_profiles, load_match_records


FEATURE_NAMES = [
    "win_rate",
    "headshot_rate",
    "avg_score",
    "avg_kills",
    "avg_deaths",
    "avg_assists",
    "avg_avg_round_score",
    "avg_avg_round_kills",
    "avg_zero_round_rate",
    "avg_avg_loadout_value",
    "avg_plant_count",
    "avg_defuse_count",
    "avg_afk_round_rate",
    "avg_spawn_round_rate",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genere une projection PCA 2D des profils de joueurs."
    )
    parser.add_argument("--matches-dir", type=Path, default=Path("matches_output"))
    parser.add_argument("--output-png", type=Path, default=Path("plots/player_profiles_pca.png"))
    parser.add_argument("--min-matches", type=int, default=10)
    return parser.parse_args()


def transpose(matrix: list[list[float]]) -> list[list[float]]:
    return [list(column) for column in zip(*matrix)]


def matmul_vector(matrix: list[list[float]], vector: list[float]) -> list[float]:
    return [sum(value * weight for value, weight in zip(row, vector)) for row in matrix]


def dot(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def norm(vector: list[float]) -> float:
    return math.sqrt(dot(vector, vector))


def normalize(vector: list[float]) -> list[float]:
    length = norm(vector) or 1.0
    return [value / length for value in vector]


def covariance_matrix(matrix: list[list[float]]) -> list[list[float]]:
    columns = transpose(matrix)
    row_count = len(matrix)
    cov: list[list[float]] = []
    for left_col in columns:
        cov_row = []
        for right_col in columns:
            cov_row.append(sum(a * b for a, b in zip(left_col, right_col)) / max(row_count - 1, 1))
        cov.append(cov_row)
    return cov


def power_iteration(matrix: list[list[float]], iterations: int = 100) -> tuple[float, list[float]]:
    vector = normalize([1.0 for _ in range(len(matrix))])
    for _ in range(iterations):
        next_vector = matmul_vector(matrix, vector)
        if norm(next_vector) == 0:
            break
        vector = normalize(next_vector)
    eigenvalue = dot(vector, matmul_vector(matrix, vector))
    return eigenvalue, vector


def deflate(matrix: list[list[float]], eigenvalue: float, eigenvector: list[float]) -> list[list[float]]:
    result: list[list[float]] = []
    for i, row in enumerate(matrix):
        new_row = []
        for j, value in enumerate(row):
            new_row.append(value - eigenvalue * eigenvector[i] * eigenvector[j])
        result.append(new_row)
    return result


def build_standardized_matrix(profiles: list[dict[str, Any]]) -> list[list[float]]:
    matrix = [[float(profile.get(feature_name, 0.0) or 0.0) for feature_name in FEATURE_NAMES] for profile in profiles]
    if not matrix:
        return []
    means = [sum(row[col] for row in matrix) / len(matrix) for col in range(len(matrix[0]))]
    stds = []
    for col in range(len(matrix[0])):
        variance = sum((row[col] - means[col]) ** 2 for row in matrix) / len(matrix)
        stds.append(math.sqrt(variance) or 1.0)
    return [[(row[col] - means[col]) / stds[col] for col in range(len(row))] for row in matrix]


def project_rows(matrix: list[list[float]], eigenvector: list[float]) -> list[float]:
    return [dot(row, eigenvector) for row in matrix]


def main() -> None:
    args = parse_args()
    if not args.matches_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.matches_dir}")

    records = load_match_records(args.matches_dir)
    profiles = [profile for profile in aggregate_player_profiles(records) if int(profile["match_count"]) >= args.min_matches]
    if not profiles:
        raise SystemExit("Aucun joueur eligible pour la projection.")

    matrix = build_standardized_matrix(profiles)
    cov = covariance_matrix(matrix)
    eigenvalue1, eigenvector1 = power_iteration(cov)
    cov2 = deflate(cov, eigenvalue1, eigenvector1)
    eigenvalue2, eigenvector2 = power_iteration(cov2)

    x_values = project_rows(matrix, eigenvector1)
    y_values = project_rows(matrix, eigenvector2)

    args.output_png.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13, 10))
    ax.set_title("Projection PCA des profils de joueurs")
    ax.set_xlabel("Composante principale 1")
    ax.set_ylabel("Composante principale 2")
    ax.grid(True, alpha=0.2)

    for profile, x_value, y_value in zip(profiles, x_values, y_values):
        size = 70 + int(profile["match_count"]) * 5
        color = "#2e86ab" if float(profile.get("headshot_rate", 0.0) or 0.0) >= 0.20 else "#d1495b"
        ax.scatter([x_value], [y_value], s=size, c=color, alpha=0.80, edgecolors="white", linewidths=0.9)
        ax.text(x_value + 0.03, y_value + 0.03, str(profile["riot_id"]), fontsize=8)

    fig.tight_layout()
    fig.savefig(args.output_png, dpi=170)
    plt.close(fig)

    print(f"Projection PNG ecrite dans: {args.output_png.resolve()}")
    print(f"Joueurs representes: {len(profiles)}")


if __name__ == "__main__":
    main()
