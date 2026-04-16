#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse ML simple des donnees Valorant dans matches_output."
    )
    parser.add_argument(
        "--matches-dir",
        type=Path,
        default=Path("matches_output"),
        help="Dossier contenant les matchs decoupes. Par defaut: matches_output",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("analysis_report.json"),
        help="Fichier JSON de sortie. Par defaut: analysis_report.json",
    )
    parser.add_argument(
        "--output-txt",
        type=Path,
        default=Path("analysis_report.txt"),
        help="Fichier texte de sortie. Par defaut: analysis_report.txt",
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
        help="Nombre minimal de matchs pour inclure un joueur dans le clustering. Par defaut: 5",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def extract_map_name(map_value: Any) -> str | None:
    if isinstance(map_value, dict):
        return str(map_value.get("name") or map_value.get("id") or "")
    if isinstance(map_value, str):
        return map_value
    return None


def load_match_records(matches_dir: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    for summary_file in sorted(matches_dir.glob("*/match_summary.json")):
        summary = load_json(summary_file)
        match_dir = summary_file.parent
        match_id = str(summary.get("match_id") or match_dir.name)
        map_name = extract_map_name(summary.get("map"))
        match_date = summary.get("match_date")
        winning_team = get_winning_team(summary)
        round_player_data = load_round_player_data(match_dir)

        team_compositions = summary.get("team_compositions", {})
        if not isinstance(team_compositions, dict):
            continue

        for team_name, players in team_compositions.items():
            if not isinstance(players, list):
                continue

            for player in players:
                if not isinstance(player, dict):
                    continue

                riot_id = str(player.get("riot_id") or "")
                puuid = str(player.get("puuid") or "")
                if not riot_id or not puuid:
                    continue

                match_stats = player.get("match_stats") if isinstance(player.get("match_stats"), dict) else {}
                round_metrics = round_player_data.get(puuid, default_round_metrics())

                records.append(
                    {
                        "match_id": match_id,
                        "match_date": match_date,
                        "map_name": map_name,
                        "riot_id": riot_id,
                        "puuid": puuid,
                        "team": str(team_name),
                        "agent": player.get("agent"),
                        "won": winning_team == str(team_name) if winning_team else None,
                        "score": int(match_stats.get("score", 0) or 0),
                        "kills": int(match_stats.get("kills", 0) or 0),
                        "deaths": int(match_stats.get("deaths", 0) or 0),
                        "assists": int(match_stats.get("assists", 0) or 0),
                        "headshots": int(match_stats.get("headshots", 0) or 0),
                        "bodyshots": int(match_stats.get("bodyshots", 0) or 0),
                        "legshots": int(match_stats.get("legshots", 0) or 0),
                        **round_metrics,
                    }
                )

    return records


def get_winning_team(summary: dict[str, Any]) -> str | None:
    teams = summary.get("teams")
    if not isinstance(teams, list):
        return None

    for team in teams:
        if isinstance(team, dict) and team.get("won") is True:
            return str(team.get("team_id") or "")
    return None


def default_round_metrics() -> dict[str, float]:
    return {
        "avg_round_score": 0.0,
        "zero_round_rate": 0.0,
        "avg_round_kills": 0.0,
        "avg_loadout_value": 0.0,
        "plant_count": 0.0,
        "defuse_count": 0.0,
        "afk_round_rate": 0.0,
        "spawn_round_rate": 0.0,
    }


def load_round_player_data(match_dir: Path) -> dict[str, dict[str, float]]:
    per_player: dict[str, dict[str, float]] = {}
    accumulators: dict[str, dict[str, float]] = defaultdict(lambda: {
        "round_count": 0.0,
        "round_score_total": 0.0,
        "round_kills_total": 0.0,
        "zero_rounds": 0.0,
        "loadout_total": 0.0,
        "plant_count": 0.0,
        "defuse_count": 0.0,
        "afk_rounds": 0.0,
        "spawn_rounds": 0.0,
    })

    for player_file in match_dir.glob("rounds/round_*/players/*.json"):
        payload = load_json(player_file)
        player = payload.get("player")
        if not isinstance(player, dict):
            continue

        puuid = str(player.get("puuid") or "")
        if not puuid:
            continue

        stats = payload.get("stats") if isinstance(payload.get("stats"), dict) else {}
        economy = payload.get("economy") if isinstance(payload.get("economy"), dict) else {}

        acc = accumulators[puuid]
        round_score = float(stats.get("score", 0) or 0)
        round_kills = float(stats.get("kills", 0) or 0)
        loadout_value = float(economy.get("loadout_value", 0) or 0)

        acc["round_count"] += 1
        acc["round_score_total"] += round_score
        acc["round_kills_total"] += round_kills
        acc["loadout_total"] += loadout_value
        acc["zero_rounds"] += 1 if round_score <= 0 else 0
        acc["plant_count"] += 1 if payload.get("plant_event") else 0
        acc["defuse_count"] += 1 if payload.get("defuse_event") else 0
        acc["afk_rounds"] += 1 if payload.get("was_afk") else 0
        acc["spawn_rounds"] += 1 if payload.get("stayed_in_spawn") else 0

    for puuid, acc in accumulators.items():
        round_count = acc["round_count"] or 1.0
        per_player[puuid] = {
            "avg_round_score": acc["round_score_total"] / round_count,
            "zero_round_rate": acc["zero_rounds"] / round_count,
            "avg_round_kills": acc["round_kills_total"] / round_count,
            "avg_loadout_value": acc["loadout_total"] / round_count,
            "plant_count": acc["plant_count"],
            "defuse_count": acc["defuse_count"],
            "afk_round_rate": acc["afk_rounds"] / round_count,
            "spawn_round_rate": acc["spawn_rounds"] / round_count,
        }

    return per_player


def aggregate_player_profiles(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_player: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_player[str(record["riot_id"])].append(record)

    profiles: list[dict[str, Any]] = []

    for riot_id, items in by_player.items():
        items.sort(key=lambda item: (item.get("match_date") or "", item["match_id"]))
        match_count = len(items)
        numeric_fields = [
            "score",
            "kills",
            "deaths",
            "assists",
            "avg_round_score",
            "avg_round_kills",
            "zero_round_rate",
            "avg_loadout_value",
            "plant_count",
            "defuse_count",
            "afk_round_rate",
            "spawn_round_rate",
        ]

        averages = {
            f"avg_{field}": sum(float(item.get(field, 0) or 0) for item in items) / match_count
            for field in numeric_fields
        }

        total_headshots = sum(int(item.get("headshots", 0) or 0) for item in items)
        total_bodyshots = sum(int(item.get("bodyshots", 0) or 0) for item in items)
        total_legshots = sum(int(item.get("legshots", 0) or 0) for item in items)
        total_shots = total_headshots + total_bodyshots + total_legshots
        hs_rate = total_headshots / total_shots if total_shots else 0.0

        wins = sum(1 for item in items if item.get("won") is True)
        agent_counter = Counter(str(item.get("agent") or "Unknown") for item in items)
        map_counter = Counter(str(item.get("map_name") or "Unknown") for item in items)

        profiles.append(
            {
                "riot_id": riot_id,
                "puuid": items[-1]["puuid"],
                "match_count": match_count,
                "first_match_date": items[0].get("match_date"),
                "last_match_date": items[-1].get("match_date"),
                "win_rate": wins / match_count if match_count else 0.0,
                "favorite_agents": agent_counter.most_common(),
                "favorite_maps": map_counter.most_common(),
                "headshot_rate": hs_rate,
                **averages,
            }
        )

    profiles.sort(key=lambda item: (-item["match_count"], item["riot_id"]))
    return profiles


def build_feature_matrix(profiles: list[dict[str, Any]], min_matches: int) -> tuple[list[dict[str, Any]], list[list[float]], list[str]]:
    feature_names = [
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

    filtered_profiles = [profile for profile in profiles if int(profile["match_count"]) >= min_matches]
    matrix = [
        [float(profile.get(feature_name, 0.0) or 0.0) for feature_name in feature_names]
        for profile in filtered_profiles
    ]
    return filtered_profiles, matrix, feature_names


def standardize_matrix(matrix: list[list[float]]) -> tuple[list[list[float]], list[float], list[float]]:
    if not matrix:
        return [], [], []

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

    scaled = [
        [(row[col] - means[col]) / stds[col] for col in range(column_count)]
        for row in matrix
    ]
    return scaled, means, stds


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
            best_cluster = min(
                range(k),
                key=lambda cluster_idx: euclidean_distance(row, centroids[cluster_idx]),
            )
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


def euclidean_distance(left: list[float], right: list[float]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)))


def summarize_clusters(
    profiles: list[dict[str, Any]],
    assignments: list[int],
    feature_names: list[str],
) -> list[dict[str, Any]]:
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for profile, assignment in zip(profiles, assignments):
        grouped[assignment].append(profile)

    summaries: list[dict[str, Any]] = []
    for cluster_id, items in sorted(grouped.items()):
        size = len(items)
        avg_score = sum(float(item["avg_score"]) for item in items) / size
        avg_kills = sum(float(item["avg_kills"]) for item in items) / size
        avg_deaths = sum(float(item["avg_deaths"]) for item in items) / size
        avg_assists = sum(float(item["avg_assists"]) for item in items) / size
        avg_win_rate = sum(float(item["win_rate"]) for item in items) / size
        avg_hs_rate = sum(float(item["headshot_rate"]) for item in items) / size
        agents = Counter()
        for item in items:
            agents.update(dict(item["favorite_agents"]))

        cluster_summary = {
            "cluster_id": cluster_id,
            "size": size,
            "avg_score": round(avg_score, 2),
            "avg_kills": round(avg_kills, 2),
            "avg_deaths": round(avg_deaths, 2),
            "avg_assists": round(avg_assists, 2),
            "avg_win_rate": round(avg_win_rate, 4),
            "avg_headshot_rate": round(avg_hs_rate, 4),
            "top_agents": agents.most_common(5),
            "players": [item["riot_id"] for item in sorted(items, key=lambda x: (-x["match_count"], x["riot_id"]))],
        }
        label, description = describe_cluster(cluster_summary)
        cluster_summary["label"] = label
        cluster_summary["description"] = description
        summaries.append(cluster_summary)

    return summaries


def describe_cluster(cluster: dict[str, Any]) -> tuple[str, str]:
    avg_score = float(cluster["avg_score"])
    avg_kills = float(cluster["avg_kills"])
    avg_deaths = float(cluster["avg_deaths"])
    avg_assists = float(cluster["avg_assists"])
    avg_win_rate = float(cluster["avg_win_rate"])
    avg_hs_rate = float(cluster["avg_headshot_rate"])

    if avg_score >= 5200 and avg_kills >= 18:
        return (
            "Carry agressif",
            "Profils tres offensifs, gros volume de kills et score eleve, souvent centres sur l'impact mecanique.",
        )

    if avg_hs_rate >= 0.24 and avg_deaths <= 12:
        return (
            "Dueliste propre",
            "Profils efficaces dans les duels, plutot propres mecaniquement, avec une bonne conversion des tirs.",
        )

    if avg_assists >= 5.3 and avg_score >= 3300:
        return (
            "Support controle",
            "Profils plus structures, avec davantage d'assists et un impact souvent lie a l'utilitaire ou au jeu d'equipe.",
        )

    if avg_score <= 2600 and avg_kills <= 9:
        return (
            "Impact limite",
            "Profils qui pesent moins statistiquement dans l'echantillon, avec un impact offensif plus faible.",
        )

    if avg_win_rate >= 0.56 and avg_deaths < avg_kills:
        return (
            "Solide et rentable",
            "Profils regulierement efficaces, avec un bon ratio impact/survie et une conversion correcte en victoires.",
        )

    return (
        "Profil polyvalent",
        "Profils intermediaires ou mixtes, sans signature statistique extreme mais avec un comportement plutot equilibre.",
    )


def build_report(profiles: list[dict[str, Any]], filtered_profiles: list[dict[str, Any]], assignments: list[int], cluster_summaries: list[dict[str, Any]]) -> dict[str, Any]:
    assignment_by_riot_id = {
        profile["riot_id"]: assignment for profile, assignment in zip(filtered_profiles, assignments)
    }

    enriched_profiles = []
    for profile in profiles:
        enriched = dict(profile)
        enriched["cluster_id"] = assignment_by_riot_id.get(profile["riot_id"])
        enriched_profiles.append(enriched)

    return {
        "player_count": len(profiles),
        "clustered_player_count": len(filtered_profiles),
        "clusters": cluster_summaries,
        "players": enriched_profiles,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_text(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append(f"Joueurs analyses: {report['player_count']}")
    lines.append(f"Joueurs clusterises: {report['clustered_player_count']}")
    lines.append("")
    lines.append("Clusters")
    lines.append("")

    for cluster in report["clusters"]:
        lines.append(f"{cluster['label']} | Cluster {cluster['cluster_id']} ({cluster['size']} joueurs)")
        lines.append(f"  {cluster['description']}")
        lines.append(
            f"  score={cluster['avg_score']} kills={cluster['avg_kills']} deaths={cluster['avg_deaths']} "
            f"assists={cluster['avg_assists']} win_rate={cluster['avg_win_rate']:.2%} hs_rate={cluster['avg_headshot_rate']:.2%}"
        )
        lines.append(
            "  agents: " + ", ".join(f"{agent} x{count}" for agent, count in cluster["top_agents"]) if cluster["top_agents"] else "  agents: aucun"
        )
        lines.append("  joueurs: " + ", ".join(cluster["players"]))
        lines.append("")

    lines.append("Joueurs")
    lines.append("")
    for player in report["players"]:
        agents = ", ".join(f"{agent} x{count}" for agent, count in player["favorite_agents"][:5])
        lines.append(
            f"{player['riot_id']} | matchs={player['match_count']} | cluster={player['cluster_id']} | "
            f"win_rate={player['win_rate']:.2%} | avg_score={player['avg_score']:.1f} | "
            f"K/D/A={player['avg_kills']:.1f}/{player['avg_deaths']:.1f}/{player['avg_assists']:.1f} | "
            f"hs={player['headshot_rate']:.2%}"
        )
        lines.append(f"  agents: {agents}")
        lines.append("")

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()

    if not args.matches_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.matches_dir}")

    records = load_match_records(args.matches_dir)
    if not records:
        raise SystemExit("Aucune donnee exploitable trouvee dans matches_output.")

    profiles = aggregate_player_profiles(records)
    filtered_profiles, matrix, feature_names = build_feature_matrix(profiles, args.min_matches)
    scaled_matrix, _, _ = standardize_matrix(matrix)
    assignments, _ = run_kmeans(scaled_matrix, args.clusters)
    cluster_summaries = summarize_clusters(filtered_profiles, assignments, feature_names)
    report = build_report(profiles, filtered_profiles, assignments, cluster_summaries)

    write_report_json(args.output_json, report)
    write_report_text(args.output_txt, report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs analyses: {report['player_count']}")
    print(f"Joueurs clusterises: {report['clustered_player_count']}")


if __name__ == "__main__":
    main()
