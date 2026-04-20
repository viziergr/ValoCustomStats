#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clusterise les joueurs selon leurs zones de tir (head/body/leg)."
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=Path("shot_zone_heatmap_report.json"),
        help="Rapport JSON produit par plot_shot_zone_heatmap.py",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("shot_zone_clusters.json"),
        help="Fichier JSON de sortie",
    )
    parser.add_argument(
        "--output-txt",
        type=Path,
        default=Path("shot_zone_clusters.txt"),
        help="Fichier texte de sortie",
    )
    parser.add_argument(
        "--clusters",
        type=int,
        default=4,
        help="Nombre de clusters. Par defaut: 4",
    )
    parser.add_argument(
        "--min-matches",
        type=int,
        default=10,
        help="Nombre minimal de matchs. Par defaut: 10",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def standardize_matrix(matrix: list[list[float]]) -> list[list[float]]:
    if not matrix:
        return []

    column_count = len(matrix[0])
    means: list[float] = []
    stds: list[float] = []
    for col in range(column_count):
        values = [row[col] for row in matrix]
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        std = math.sqrt(variance) or 1.0
        means.append(mean)
        stds.append(std)

    return [[(row[col] - means[col]) / stds[col] for col in range(column_count)] for row in matrix]


def euclidean_distance(left: list[float], right: list[float]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)))


def run_kmeans(matrix: list[list[float]], k: int, iterations: int = 30) -> tuple[list[int], list[list[float]]]:
    if not matrix:
        return [], []

    k = max(1, min(k, len(matrix)))
    rnd = random.Random(42)
    centroids = [row[:] for row in rnd.sample(matrix, k)]
    assignments = [0] * len(matrix)

    for _ in range(iterations):
        changed = False

        for idx, row in enumerate(matrix):
            best_cluster = min(range(k), key=lambda cluster_idx: euclidean_distance(row, centroids[cluster_idx]))
            if assignments[idx] != best_cluster:
                assignments[idx] = best_cluster
                changed = True

        new_centroids: list[list[float]] = []
        for cluster_idx in range(k):
            cluster_rows = [row for row, assignment in zip(matrix, assignments) if assignment == cluster_idx]
            if not cluster_rows:
                new_centroids.append(centroids[cluster_idx])
                continue
            new_centroids.append(
                [sum(row[col] for row in cluster_rows) / len(cluster_rows) for col in range(len(matrix[0]))]
            )

        centroids = new_centroids
        if not changed:
            break

    return assignments, centroids


def describe_cluster(avg_head: float, avg_body: float, avg_leg: float) -> tuple[str, str]:
    if avg_head >= 0.22 and avg_leg <= 0.08:
        return (
            "Precision tete",
            "Profils qui convertissent une part elevee de leurs impacts en headshots, avec peu de tirs bas.",
        )
    if avg_leg >= 0.14:
        return (
            "Profil jambes",
            "Profils qui touchent plus souvent bas que la moyenne, avec une precision verticale moins propre.",
        )
    if avg_body >= 0.75:
        return (
            "Centre de masse",
            "Profils tres centres sur le bodyshot, souvent plus stables mais moins explosifs sur la tete.",
        )
    if avg_head >= 0.17:
        return (
            "Precision mixte",
            "Profils assez propres, avec une bonne part de headshots sans etre full aim-head.",
        )
    return (
        "Profil equilibre",
        "Profils intermediaires, sans specialisation extreme entre tete, corps et jambes.",
    )


def build_report(players: list[dict[str, Any]], assignments: list[int]) -> dict[str, Any]:
    clusters: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for player, assignment in zip(players, assignments):
        clusters[assignment].append(player)

    cluster_rows: list[dict[str, Any]] = []
    for cluster_id, items in sorted(clusters.items()):
        size = len(items)
        avg_head = sum(float(item["head_rate"]) for item in items) / size
        avg_body = sum(float(item["body_rate"]) for item in items) / size
        avg_leg = sum(float(item["leg_rate"]) for item in items) / size
        avg_matches = sum(int(item["match_count"]) for item in items) / size
        avg_total_shots = sum(int(item["total_shots"]) for item in items) / size
        label, description = describe_cluster(avg_head, avg_body, avg_leg)
        cluster_rows.append(
            {
                "cluster_id": cluster_id,
                "label": label,
                "description": description,
                "size": size,
                "avg_head_rate": avg_head,
                "avg_body_rate": avg_body,
                "avg_leg_rate": avg_leg,
                "avg_match_count": avg_matches,
                "avg_total_shots": avg_total_shots,
                "players": [item["riot_id"] for item in sorted(items, key=lambda x: (-x["match_count"], x["riot_id"]))],
            }
        )

    enriched_players = []
    for player, assignment in zip(players, assignments):
        enriched = dict(player)
        enriched["cluster_id"] = assignment
        cluster = next((row for row in cluster_rows if row["cluster_id"] == assignment), None)
        if cluster:
            enriched["cluster_label"] = cluster["label"]
        enriched_players.append(enriched)

    return {
        "player_count": len(players),
        "clusters": cluster_rows,
        "players": enriched_players,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append(f"Joueurs analyses: {report['player_count']}")
    lines.append("")
    lines.append("Clusters des zones de tir")
    lines.append("")

    for cluster in report["clusters"]:
        lines.append(f"{cluster['label']} | Cluster {cluster['cluster_id']} ({cluster['size']} joueurs)")
        lines.append(f"  {cluster['description']}")
        lines.append(
            f"  head={cluster['avg_head_rate']:.2%} body={cluster['avg_body_rate']:.2%} leg={cluster['avg_leg_rate']:.2%} "
            f"matchs={cluster['avg_match_count']:.1f} impacts={cluster['avg_total_shots']:.1f}"
        )
        lines.append("  joueurs: " + ", ".join(cluster["players"]))
        lines.append("")

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.report_json.is_file():
        raise SystemExit(
            f"Rapport introuvable: {args.report_json}. Lance d'abord plot_shot_zone_heatmap.py."
        )

    report = load_json(args.report_json)
    players = [
        player
        for player in report.get("players", [])
        if isinstance(player, dict) and int(player.get("match_count", 0) or 0) >= args.min_matches
    ]
    if not players:
        raise SystemExit("Aucun joueur eligible pour le clustering.")

    matrix = [
        [
            float(player.get("head_rate", 0.0) or 0.0),
            float(player.get("body_rate", 0.0) or 0.0),
            float(player.get("leg_rate", 0.0) or 0.0),
        ]
        for player in players
    ]
    scaled = standardize_matrix(matrix)
    assignments, _centroids = run_kmeans(scaled, args.clusters)
    cluster_report = build_report(players, assignments)
    write_report_json(args.output_json, cluster_report)
    write_report_txt(args.output_txt, cluster_report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs clusterises: {cluster_report['player_count']}")


if __name__ == "__main__":
    main()
