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
        description="Clusterise les joueurs selon leurs performances contre le genre lore des agents ennemis."
    )
    parser.add_argument("--input-json", type=Path, default=Path("agent_genders_report.json"))
    parser.add_argument("--output-json", type=Path, default=Path("gender_profile_clusters.json"))
    parser.add_argument("--output-txt", type=Path, default=Path("gender_profile_clusters.txt"))
    parser.add_argument("--clusters", type=int, default=4)
    parser.add_argument("--min-matches", type=int, default=5)
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def get_gender_order(report: dict[str, Any]) -> list[str]:
    global_genders = report.get("global_vs_dominant_gender", {})
    if not isinstance(global_genders, dict):
        return []
    return sorted(global_genders.keys())


def build_feature_matrix(report: dict[str, Any], min_matches: int) -> tuple[list[dict[str, Any]], list[list[float]], list[str]]:
    players = report.get("players", [])
    if not isinstance(players, list):
        return [], [], []

    genders = get_gender_order(report)
    feature_names: list[str] = []
    for gender in genders:
        feature_names.extend([
            f"{gender}_win_rate",
            f"{gender}_avg_score",
            f"{gender}_avg_kills",
            f"{gender}_avg_deaths",
        ])

    filtered_players: list[dict[str, Any]] = []
    matrix: list[list[float]] = []
    for player in players:
        if not isinstance(player, dict):
            continue
        if int(player.get("match_count", 0) or 0) < min_matches:
            continue
        dominant = player.get("vs_dominant_gender", {})
        if not isinstance(dominant, dict):
            continue
        row: list[float] = []
        for gender in genders:
            stats = dominant.get(gender, {})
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
    means = []
    stds = []
    for col in range(len(matrix[0])):
        values = [row[col] for row in matrix]
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        std = math.sqrt(variance) or 1.0
        means.append(mean)
        stds.append(std)
    return [[(row[col] - means[col]) / stds[col] for col in range(len(row))] for row in matrix]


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
            best = min(range(k), key=lambda cluster: euclidean_distance(row, centroids[cluster]))
            if assignments[idx] != best:
                assignments[idx] = best
                changed = True
        new_centroids = []
        for cluster in range(k):
            rows = [row for row, assignment in zip(matrix, assignments) if assignment == cluster]
            if not rows:
                new_centroids.append(centroids[cluster])
                continue
            new_centroids.append([sum(row[col] for row in rows) / len(rows) for col in range(len(matrix[0]))])
        centroids = new_centroids
        if not changed:
            break
    return assignments, centroids


def describe_cluster(summary: dict[str, Any]) -> tuple[str, str]:
    best_gender = summary["best_gender"]
    worst_gender = summary["worst_gender"]
    diff = summary["best_win_rate"] - summary["worst_win_rate"]
    if best_gender == worst_gender or diff < 0.08:
        return (
            "Profil genre stable",
            "Ce groupe varie peu selon le genre lore dominant de la composition ennemie.",
        )
    return (
        f"Plus a l'aise contre {best_gender}",
        f"Ce groupe performe mieux contre les compositions a dominante {best_gender} que contre {worst_gender}.",
    )


def summarize_clusters(players: list[dict[str, Any]], assignments: list[int], genders: list[str]) -> list[dict[str, Any]]:
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for player, assignment in zip(players, assignments):
        grouped[assignment].append(player)

    clusters = []
    for cluster_id, items in sorted(grouped.items()):
        gender_means = {}
        for gender in genders:
            win_rates = []
            scores = []
            for item in items:
                stats = item.get("vs_dominant_gender", {}).get(gender, {})
                if isinstance(stats, dict) and int(stats.get("match_count", 0) or 0) > 0:
                    win_rates.append(float(stats.get("win_rate", 0.0) or 0.0))
                    scores.append(float(stats.get("avg_score", 0.0) or 0.0))
            gender_means[gender] = {
                "avg_win_rate": sum(win_rates) / len(win_rates) if win_rates else 0.0,
                "avg_score": sum(scores) / len(scores) if scores else 0.0,
            }
        ranked = sorted(gender_means.items(), key=lambda item: item[1]["avg_win_rate"], reverse=True)
        best_gender = ranked[0][0] if ranked else "Inconnu"
        worst_gender = ranked[-1][0] if ranked else "Inconnu"
        summary = {
            "cluster_id": cluster_id,
            "size": len(items),
            "players": [str(item.get("riot_id") or "") for item in sorted(items, key=lambda x: (-int(x.get("match_count", 0) or 0), str(x.get("riot_id") or "")))],
            "gender_means": gender_means,
            "best_gender": best_gender,
            "worst_gender": worst_gender,
            "best_win_rate": gender_means[best_gender]["avg_win_rate"] if best_gender in gender_means else 0.0,
            "worst_win_rate": gender_means[worst_gender]["avg_win_rate"] if worst_gender in gender_means else 0.0,
        }
        label, description = describe_cluster(summary)
        summary["label"] = label
        summary["description"] = description
        clusters.append(summary)
    return clusters


def build_report(players: list[dict[str, Any]], assignments: list[int], clusters: list[dict[str, Any]]) -> dict[str, Any]:
    assignment_by_riot = {str(player.get("riot_id") or ""): assignment for player, assignment in zip(players, assignments)}
    enriched = []
    for player in players:
        row = dict(player)
        row["cluster_id"] = assignment_by_riot.get(str(player.get("riot_id") or ""))
        enriched.append(row)
    return {"player_count": len(players), "clusters": clusters, "players": enriched}


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append(f"Joueurs clusterises: {report['player_count']}")
    lines.append("")
    for cluster in report["clusters"]:
        lines.append(f"{cluster['label']} | Cluster {cluster['cluster_id']} ({cluster['size']} joueurs)")
        lines.append(f"  {cluster['description']}")
        lines.append(
            f"  Meilleur genre: {cluster['best_gender']} ({cluster['best_win_rate']:.2%}) | "
            f"Plus difficile: {cluster['worst_gender']} ({cluster['worst_win_rate']:.2%})"
        )
        lines.append("  Joueurs: " + ", ".join(cluster["players"]))
        for gender, stats in sorted(cluster["gender_means"].items()):
            lines.append(f"    {gender}: win_rate={stats['avg_win_rate']:.2%} score={stats['avg_score']:.1f}")
        lines.append("")
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.input_json.is_file():
        raise SystemExit(f"Fichier introuvable: {args.input_json}")
    report = load_json(args.input_json)
    players, matrix, _ = build_feature_matrix(report, args.min_matches)
    if not players:
        raise SystemExit("Aucun joueur ne passe le seuil minimal de matchs.")
    scaled = standardize_matrix(matrix)
    assignments, _ = run_kmeans(scaled, args.clusters)
    genders = get_gender_order(report)
    clusters = summarize_clusters(players, assignments, genders)
    final = build_report(players, assignments, clusters)
    write_report_json(args.output_json, final)
    write_report_txt(args.output_txt, final)
    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs clusterises: {final['player_count']}")


if __name__ == "__main__":
    main()
