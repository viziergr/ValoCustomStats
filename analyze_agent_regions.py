#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


AGENT_REGION_MAP = {
    "Astra": "Afrique",
    "Breach": "Europe",
    "Brimstone": "Ameriques",
    "Chamber": "Europe",
    "Clove": "Europe",
    "Cypher": "Afrique",
    "Deadlock": "Europe",
    "Fade": "Moyen-Orient",
    "Gekko": "Ameriques",
    "Harbor": "Asie du Sud",
    "Iso": "Asie de l'Est",
    "Jett": "Asie de l'Est",
    "KAY/O": "Inconnu",
    "Killjoy": "Europe",
    "Miks": "Inconnu",
    "Neon": "Asie du Sud-Est",
    "Omen": "Inconnu",
    "Phoenix": "Europe",
    "Raze": "Ameriques",
    "Reyna": "Ameriques",
    "Sage": "Asie de l'Est",
    "Skye": "Oceanie",
    "Sova": "Europe",
    "Tejo": "Ameriques",
    "Veto": "Inconnu",
    "Viper": "Ameriques",
    "Vyse": "Inconnu",
    "Waylay": "Asie du Sud-Est",
    "Yoru": "Asie de l'Est",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse les performances contre les regions d'origine lore des agents ennemis."
    )
    parser.add_argument(
        "--matches-dir",
        type=Path,
        default=Path("matches_output"),
        help="Dossier matches_output. Par defaut: matches_output",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("agent_regions_report.json"),
        help="Fichier JSON de sortie",
    )
    parser.add_argument(
        "--output-txt",
        type=Path,
        default=Path("agent_regions_report.txt"),
        help="Fichier texte de sortie",
    )
    parser.add_argument(
        "--min-matches",
        type=int,
        default=3,
        help="Nombre minimal de matchs pour afficher un joueur dans le rapport texte",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def load_match_summaries(matches_dir: Path) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for summary_file in sorted(matches_dir.glob("*/match_summary.json")):
        summaries.append(load_json(summary_file))
    return summaries


def get_winning_team(summary: dict[str, Any]) -> str | None:
    teams = summary.get("teams")
    if not isinstance(teams, list):
        return None
    for team in teams:
        if isinstance(team, dict) and team.get("won") is True:
            return str(team.get("team_id") or "")
    return None


def region_for_agent(agent_name: str | None) -> str:
    if not agent_name:
        return "Inconnu"
    return AGENT_REGION_MAP.get(agent_name, "Inconnu")


def summarize_enemy_regions(enemy_players: list[dict[str, Any]]) -> dict[str, Any]:
    counter = Counter()
    for player in enemy_players:
        if not isinstance(player, dict):
            continue
        counter[region_for_agent(str(player.get("agent") or ""))] += 1

    if not counter:
        return {
            "counts": {},
            "dominant_regions": ["Inconnu"],
        }

    max_count = max(counter.values())
    dominant_regions = sorted([region for region, count in counter.items() if count == max_count])
    return {
        "counts": dict(counter),
        "dominant_regions": dominant_regions,
    }


def build_records(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    for summary in summaries:
        match_id = str(summary.get("match_id") or "")
        match_date = summary.get("match_date")
        winning_team = get_winning_team(summary)
        team_compositions = summary.get("team_compositions", {})
        if not isinstance(team_compositions, dict):
            continue

        teams = {
            str(team_name): players
            for team_name, players in team_compositions.items()
            if isinstance(players, list)
        }

        for team_name, players in teams.items():
            enemy_team_names = [name for name in teams.keys() if name != team_name]
            enemy_players = []
            for enemy_team_name in enemy_team_names:
                enemy_players.extend(teams[enemy_team_name])

            enemy_region_summary = summarize_enemy_regions(enemy_players)

            for player in players:
                if not isinstance(player, dict):
                    continue
                stats = player.get("match_stats") if isinstance(player.get("match_stats"), dict) else {}
                riot_id = str(player.get("riot_id") or "")
                if not riot_id:
                    continue

                records.append(
                    {
                        "match_id": match_id,
                        "match_date": match_date,
                        "riot_id": riot_id,
                        "agent": player.get("agent"),
                        "team": team_name,
                        "won": winning_team == team_name if winning_team else None,
                        "score": int(stats.get("score", 0) or 0),
                        "kills": int(stats.get("kills", 0) or 0),
                        "deaths": int(stats.get("deaths", 0) or 0),
                        "assists": int(stats.get("assists", 0) or 0),
                        "enemy_region_counts": enemy_region_summary["counts"],
                        "enemy_dominant_regions": enemy_region_summary["dominant_regions"],
                    }
                )

    return records


def empty_stat_block() -> dict[str, Any]:
    return {
        "match_count": 0,
        "wins": 0,
        "score_total": 0,
        "kills_total": 0,
        "deaths_total": 0,
        "assists_total": 0,
    }


def update_stat_block(block: dict[str, Any], record: dict[str, Any]) -> None:
    block["match_count"] += 1
    block["wins"] += 1 if record.get("won") is True else 0
    block["score_total"] += int(record.get("score", 0) or 0)
    block["kills_total"] += int(record.get("kills", 0) or 0)
    block["deaths_total"] += int(record.get("deaths", 0) or 0)
    block["assists_total"] += int(record.get("assists", 0) or 0)


def finalize_stat_block(block: dict[str, Any]) -> dict[str, Any]:
    match_count = block["match_count"] or 1
    return {
        "match_count": block["match_count"],
        "win_rate": block["wins"] / match_count,
        "avg_score": block["score_total"] / match_count,
        "avg_kills": block["kills_total"] / match_count,
        "avg_deaths": block["deaths_total"] / match_count,
        "avg_assists": block["assists_total"] / match_count,
    }


def build_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    global_vs_dominant: dict[str, dict[str, Any]] = defaultdict(empty_stat_block)
    global_vs_presence: dict[str, dict[str, Any]] = defaultdict(empty_stat_block)
    players: dict[str, dict[str, Any]] = {}

    for record in records:
        for region in record["enemy_dominant_regions"]:
            update_stat_block(global_vs_dominant[region], record)

        for region in record["enemy_region_counts"].keys():
            update_stat_block(global_vs_presence[region], record)

        riot_id = record["riot_id"]
        if riot_id not in players:
            players[riot_id] = {
                "match_count": 0,
                "favorite_agents": Counter(),
                "vs_dominant_region": defaultdict(empty_stat_block),
                "vs_presence_region": defaultdict(empty_stat_block),
            }

        players[riot_id]["match_count"] += 1
        players[riot_id]["favorite_agents"][str(record.get("agent") or "Inconnu")] += 1

        for region in record["enemy_dominant_regions"]:
            update_stat_block(players[riot_id]["vs_dominant_region"][region], record)

        for region in record["enemy_region_counts"].keys():
            update_stat_block(players[riot_id]["vs_presence_region"][region], record)

    player_reports = []
    for riot_id, payload in players.items():
        player_reports.append(
            {
                "riot_id": riot_id,
                "match_count": payload["match_count"],
                "favorite_agents": payload["favorite_agents"].most_common(),
                "vs_dominant_region": {
                    region: finalize_stat_block(block)
                    for region, block in sorted(payload["vs_dominant_region"].items())
                },
                "vs_presence_region": {
                    region: finalize_stat_block(block)
                    for region, block in sorted(payload["vs_presence_region"].items())
                },
            }
        )

    player_reports.sort(key=lambda item: (-item["match_count"], item["riot_id"]))

    return {
        "agent_region_map": AGENT_REGION_MAP,
        "global_vs_dominant_region": {
            region: finalize_stat_block(block)
            for region, block in sorted(global_vs_dominant.items())
        },
        "global_vs_presence_region": {
            region: finalize_stat_block(block)
            for region, block in sorted(global_vs_presence.items())
        },
        "players": player_reports,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any], min_matches: int) -> None:
    lines: list[str] = []
    lines.append("Analyse des performances contre les regions d'origine des agents ennemis")
    lines.append("")
    lines.append("Global - region dominante ennemie")
    lines.append("")

    for region, stats in report["global_vs_dominant_region"].items():
        lines.append(
            f"{region}: matchs={stats['match_count']} win_rate={stats['win_rate']:.2%} "
            f"score={stats['avg_score']:.1f} K/D/A={stats['avg_kills']:.1f}/{stats['avg_deaths']:.1f}/{stats['avg_assists']:.1f}"
        )

    lines.append("")
    lines.append("Global - presence d'au moins un agent ennemi de la region")
    lines.append("")

    for region, stats in report["global_vs_presence_region"].items():
        lines.append(
            f"{region}: matchs={stats['match_count']} win_rate={stats['win_rate']:.2%} "
            f"score={stats['avg_score']:.1f} K/D/A={stats['avg_kills']:.1f}/{stats['avg_deaths']:.1f}/{stats['avg_assists']:.1f}"
        )

    lines.append("")
    lines.append("Joueurs")
    lines.append("")

    for player in report["players"]:
        if int(player["match_count"]) < min_matches:
            continue
        agents = ", ".join(f"{agent} x{count}" for agent, count in player["favorite_agents"][:5])
        lines.append(f"{player['riot_id']} | matchs={player['match_count']} | agents={agents}")
        lines.append("  Region dominante ennemie:")
        for region, stats in player["vs_dominant_region"].items():
            lines.append(
                f"    {region}: matchs={stats['match_count']} win_rate={stats['win_rate']:.2%} "
                f"score={stats['avg_score']:.1f} K/D/A={stats['avg_kills']:.1f}/{stats['avg_deaths']:.1f}/{stats['avg_assists']:.1f}"
            )
        lines.append("  Presence region ennemie:")
        for region, stats in player["vs_presence_region"].items():
            lines.append(
                f"    {region}: matchs={stats['match_count']} win_rate={stats['win_rate']:.2%} "
                f"score={stats['avg_score']:.1f} K/D/A={stats['avg_kills']:.1f}/{stats['avg_deaths']:.1f}/{stats['avg_assists']:.1f}"
            )
        lines.append("")

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()

    if not args.matches_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.matches_dir}")

    summaries = load_match_summaries(args.matches_dir)
    if not summaries:
        raise SystemExit("Aucun match_summary.json trouve.")

    records = build_records(summaries)
    report = build_report(records)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report, args.min_matches)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs analyses: {len(report['players'])}")


if __name__ == "__main__":
    main()
