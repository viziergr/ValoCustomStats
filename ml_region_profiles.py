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
        description="Clusterise les joueurs selon leurs performances contre les regions d'agents ennemis."
    )
    parser.add_argument(
        "--input-json",
        type=Path,
        default=Path("agent_regions_report.json"),
        help="Rapport JSON produit par analyze_agent_regions.py",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("region_profile_clusters.json"),
        help="Fichier JSON de sortie",
    )
    parser.add_argument(
        "--output-txt",
        type=Path,
        default=Path("region_profile_clusters.txt"),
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
        default=5,
        help="Nombre minimal de matchs pour inclure un joueur. Par defaut: 5",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def get_region_order(report: dict[str, Any]) -> list[str]:
    global_regions = report.get("global_vs_dominant_region", {})
    if not isinstance(global_regions, dict):
        return []
    return sorted(global_regions.keys())


def build_feature_matrix(report: dict[str, Any], min_matches: int) -> tuple[list[dict[str, Any]], list[list[float]], list[str]]:
    players = report.get("players", [])
    if not isinstance(players, list):
        return [], [], []

    regions = get_region_order(report)
    feature_names: list[str] = []
    for region in regions:
        feature_names.extend([
            f"{region}_win_rate",
            f"{region}_avg_score",
            f"{region}_avg_kills",
            f"{region}_avg_deaths",
        ])

    filtered_players: list[dict[str, Any]] = []
    matrix: list[list[float]] = []

    for player in players:
        if not isinstance(player, dict):
            continue
        if int(player.get("match_count", 0) or 0) < min_matches:
            continue

        dominant = player.get("vs_dominant_region", {})
        if not isinstance(dominant, dict):
            continue

        row: list[float] = []
        for region in regions:
            stats = dominant.get(region, {})
            if not isinstance(stats, dict):
                stats = {}
            row.extend([
                float(stats.get("win_rate", 0.0) or 0.0),
                float(stats.get("avg_score", 0.0) or 0.0),
                float(stats.get("avg_kills", 0.0) or 0.0),
                float(stats.get("avg_deaths", 0.0) or 0.0),
            ])

        filtered_players.append(player)
        matrix.append(row)

    return filtered_players, matrix, feature_names


def standardize_matrix(matrix: list[list[float]]) -> list[list[float]]:
    if not matrix:
        return []

    column_count = len(matrix[0])
    means = []
    stds = []

    for col in range(column_count):
        values = [row[col] for row in matrix]
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        std = math.sqrt(variance) or 1.0
        means.append(mean)
        stds.append(std)

    return [
        [(row[col] - means[col]) / stds[col] for col in range(column_count)]
        for row in matrix
    ]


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
            new_centroids.append([
                sum(row[col] for row in cluster_rows) / len(cluster_rows)
                for col in range(len(matrix[0]))
            ])

        centroids = new_centroids
        if not changed:
            break

    return assignments, centroids


def describe_region_cluster(cluster_summary: dict[str, Any]) -> tuple[str, str]:
    best_region = cluster_summary["best_region"]
    worst_region = cluster_summary["worst_region"]
    best_win_rate = cluster_summary["best_region_win_rate"]
    worst_win_rate = cluster_summary["worst_region_win_rate"]

    if best_region == worst_region:
        return (
            "Profil regional stable",
            "Le profil semble relativement uniforme d'une region lore a l'autre.",
        )

    if best_win_rate - worst_win_rate >= 0.18:
        return (
            f"Fort contre {best_region}",
            f"Ce groupe performe nettement mieux contre les compositions ennemies dominees par {best_region} que contre {worst_region}.",
        )

    return (
        "Profil regional nuance",
        f"Ce groupe montre des variations moderees selon les regions, avec un leger avantage contre {best_region}.",
    )


def summarize_clusters(players: list[dict[str, Any]], assignments: list[int], regions: list[str]) -> list[dict[str, Any]]:
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for player, assignment in zip(players, assignments):
        grouped[assignment].append(player)

    summaries: list[dict[str, Any]] = []

    for cluster_id, items in sorted(grouped.items()):
        region_means = {}
        for region in regions:
            win_rates = []
            scores = []
            for item in items:
                stats = item.get("vs_dominant_region", {}).get(region, {})
                if isinstance(stats, dict) and int(stats.get("match_count", 0) or 0) > 0:
                    win_rates.append(float(stats.get("win_rate", 0.0) or 0.0))
                    scores.append(float(stats.get("avg_score", 0.0) or 0.0))
            region_means[region] = {
                "avg_win_rate": sum(win_rates) / len(win_rates) if win_rates else 0.0,
                "avg_score": sum(scores) / len(scores) if scores else 0.0,
            }

        ranked_regions = sorted(region_means.items(), key=lambda item: item[1]["avg_win_rate"], reverse=True)
        best_region = ranked_regions[0][0] if ranked_regions else "Inconnu"
        worst_region = ranked_regions[-1][0] if ranked_regions else "Inconnu"
        summary = {
            "cluster_id": cluster_id,
            "size": len(items),
            "players": [str(item.get("riot_id") or "") for item in sorted(items, key=lambda x: (-int(x.get("match_count", 0) or 0), str(x.get("riot_id") or "")))],
            "region_means": region_means,
            "best_region": best_region,
            "best_region_win_rate": region_means[best_region]["avg_win_rate"] if best_region in region_means else 0.0,
            "worst_region": worst_region,
            "worst_region_win_rate": region_means[worst_region]["avg_win_rate"] if worst_region in region_means else 0.0,
        }
        label, description = describe_region_cluster(summary)
        summary["label"] = label
        summary["description"] = description
        summaries.append(summary)

    return summaries


def build_report(players: list[dict[str, Any]], assignments: list[int], clusters: list[dict[str, Any]]) -> dict[str, Any]:
    assignment_by_riot_id = {
        str(player.get("riot_id") or ""): assignment
        for player, assignment in zip(players, assignments)
    }

    enriched_players = []
    for player in players:
        enriched = dict(player)
        enriched["cluster_id"] = assignment_by_riot_id.get(str(player.get("riot_id") or ""))
        enriched_players.append(enriched)

    return {
        "player_count": len(players),
        "clusters": clusters,
        "players": enriched_players,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append(f"Joueurs clusterises: {report['player_count']}")
    lines.append("")
    lines.append("Clusters regionaux")
    lines.append("")

    for cluster in report["clusters"]:
        lines.append(f"{cluster['label']} | Cluster {cluster['cluster_id']} ({cluster['size']} joueurs)")
        lines.append(f"  {cluster['description']}")
        lines.append(
            f"  Meilleure region: {cluster['best_region']} ({cluster['best_region_win_rate']:.2%}) | "
            f"Plus difficile: {cluster['worst_region']} ({cluster['worst_region_win_rate']:.2%})"
        )
        lines.append("  Joueurs: " + ", ".join(cluster["players"]))
        lines.append("  Regions:")
        for region, stats in sorted(cluster["region_means"].items()):
            lines.append(
                f"    {region}: win_rate={stats['avg_win_rate']:.2%} score={stats['avg_score']:.1f}"
            )
        lines.append("")

    lines.append("Joueurs")
    lines.append("")
    for player in report["players"]:
        lines.append(
            f"{player['riot_id']} | matchs={player['match_count']} | cluster={player['cluster_id']} | "
            f"agents={', '.join(f'{agent} x{count}' for agent, count in player.get('favorite_agents', [])[:4])}"
        )
        dominant = player.get("vs_dominant_region", {})
        if isinstance(dominant, dict):
            ranked = sorted(
                [
                    (region, stats)
                    for region, stats in dominant.items()
                    if isinstance(stats, dict) and int(stats.get("match_count", 0) or 0) > 0
                ],
                key=lambda item: float(item[1].get("win_rate", 0.0) or 0.0),
                reverse=True,
            )
            if ranked:
                best_region, best_stats = ranked[0]
                worst_region, worst_stats = ranked[-1]
                lines.append(
                    f"  Mieux contre {best_region}: {float(best_stats.get('win_rate', 0.0) or 0.0):.2%} | "
                    f"Plus dur contre {worst_region}: {float(worst_stats.get('win_rate', 0.0) or 0.0):.2%}"
                )
        lines.append("")

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()

    if not args.input_json.is_file():
        raise SystemExit(f"Fichier introuvable: {args.input_json}")

    report = load_json(args.input_json)
    players, matrix, _feature_names = build_feature_matrix(report, args.min_matches)
    if not players:
        raise SystemExit("Aucun joueur ne passe le seuil minimal de matchs.")

    scaled = standardize_matrix(matrix)
    assignments, _centroids = run_kmeans(scaled, args.clusters)
    regions = get_region_order(report)
    cluster_summaries = summarize_clusters(players, assignments, regions)
    final_report = build_report(players, assignments, cluster_summaries)

    write_report_json(args.output_json, final_report)
    write_report_txt(args.output_txt, final_report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs clusterises: {final_report['player_count']}")


if __name__ == "__main__":
    main()
