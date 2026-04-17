#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


AGENT_GENDER_MAP = {
    "Astra": "Féminin",
    "Breach": "Masculin",
    "Brimstone": "Masculin",
    "Chamber": "Masculin",
    "Clove": "Non-binaire",
    "Cypher": "Masculin",
    "Deadlock": "Féminin",
    "Fade": "Féminin",
    "Gekko": "Masculin",
    "Harbor": "Masculin",
    "Iso": "Masculin",
    "Jett": "Féminin",
    "KAY/O": "Inconnu",
    "Killjoy": "Féminin",
    "Miks": "Inconnu",
    "Neon": "Féminin",
    "Omen": "Masculin",
    "Phoenix": "Masculin",
    "Raze": "Féminin",
    "Reyna": "Féminin",
    "Sage": "Féminin",
    "Skye": "Féminin",
    "Sova": "Masculin",
    "Tejo": "Masculin",
    "Veto": "Inconnu",
    "Viper": "Féminin",
    "Vyse": "Inconnu",
    "Waylay": "Inconnu",
    "Yoru": "Masculin",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse les performances contre le genre lore des agents ennemis."
    )
    parser.add_argument("--matches-dir", type=Path, default=Path("matches_output"))
    parser.add_argument("--output-json", type=Path, default=Path("agent_genders_report.json"))
    parser.add_argument("--output-txt", type=Path, default=Path("agent_genders_report.txt"))
    parser.add_argument("--min-matches", type=int, default=5)
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def load_match_summaries(matches_dir: Path) -> list[dict[str, Any]]:
    return [load_json(path) for path in sorted(matches_dir.glob("*/match_summary.json"))]


def get_winning_team(summary: dict[str, Any]) -> str | None:
    teams = summary.get("teams")
    if not isinstance(teams, list):
        return None
    for team in teams:
        if isinstance(team, dict) and team.get("won") is True:
            return str(team.get("team_id") or "")
    return None


def gender_for_agent(agent_name: str | None) -> str:
    if not agent_name:
        return "Inconnu"
    return AGENT_GENDER_MAP.get(agent_name, "Inconnu")


def summarize_enemy_genders(enemy_players: list[dict[str, Any]]) -> dict[str, Any]:
    counter = Counter()
    for player in enemy_players:
        if not isinstance(player, dict):
            continue
        counter[gender_for_agent(str(player.get("agent") or ""))] += 1

    if not counter:
        return {"counts": {}, "dominant_genders": ["Inconnu"]}

    max_count = max(counter.values())
    dominant = sorted([gender for gender, count in counter.items() if count == max_count])
    return {"counts": dict(counter), "dominant_genders": dominant}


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


def build_records(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    for summary in summaries:
        winning_team = get_winning_team(summary)
        team_compositions = summary.get("team_compositions", {})
        if not isinstance(team_compositions, dict):
            continue

        teams = {str(team): players for team, players in team_compositions.items() if isinstance(players, list)}
        for team_name, players in teams.items():
            enemy_players: list[dict[str, Any]] = []
            for other_team, other_players in teams.items():
                if other_team != team_name:
                    enemy_players.extend(other_players)

            enemy_gender_summary = summarize_enemy_genders(enemy_players)

            for player in players:
                if not isinstance(player, dict):
                    continue
                stats = player.get("match_stats") if isinstance(player.get("match_stats"), dict) else {}
                riot_id = str(player.get("riot_id") or "")
                if not riot_id:
                    continue
                records.append(
                    {
                        "riot_id": riot_id,
                        "agent": player.get("agent"),
                        "won": winning_team == team_name if winning_team else None,
                        "score": int(stats.get("score", 0) or 0),
                        "kills": int(stats.get("kills", 0) or 0),
                        "deaths": int(stats.get("deaths", 0) or 0),
                        "assists": int(stats.get("assists", 0) or 0),
                        "enemy_gender_counts": enemy_gender_summary["counts"],
                        "enemy_dominant_genders": enemy_gender_summary["dominant_genders"],
                    }
                )

    return records


def build_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    global_vs_dominant: dict[str, dict[str, Any]] = defaultdict(empty_stat_block)
    global_vs_presence: dict[str, dict[str, Any]] = defaultdict(empty_stat_block)
    players: dict[str, dict[str, Any]] = {}

    for record in records:
        for gender in record["enemy_dominant_genders"]:
            update_stat_block(global_vs_dominant[gender], record)
        for gender in record["enemy_gender_counts"].keys():
            update_stat_block(global_vs_presence[gender], record)

        riot_id = record["riot_id"]
        if riot_id not in players:
            players[riot_id] = {
                "match_count": 0,
                "favorite_agents": Counter(),
                "vs_dominant_gender": defaultdict(empty_stat_block),
                "vs_presence_gender": defaultdict(empty_stat_block),
            }

        players[riot_id]["match_count"] += 1
        players[riot_id]["favorite_agents"][str(record.get("agent") or "Inconnu")] += 1

        for gender in record["enemy_dominant_genders"]:
            update_stat_block(players[riot_id]["vs_dominant_gender"][gender], record)
        for gender in record["enemy_gender_counts"].keys():
            update_stat_block(players[riot_id]["vs_presence_gender"][gender], record)

    player_reports = []
    for riot_id, payload in players.items():
        player_reports.append(
            {
                "riot_id": riot_id,
                "match_count": payload["match_count"],
                "favorite_agents": payload["favorite_agents"].most_common(),
                "vs_dominant_gender": {
                    gender: finalize_stat_block(block)
                    for gender, block in sorted(payload["vs_dominant_gender"].items())
                },
                "vs_presence_gender": {
                    gender: finalize_stat_block(block)
                    for gender, block in sorted(payload["vs_presence_gender"].items())
                },
            }
        )
    player_reports.sort(key=lambda item: (-item["match_count"], item["riot_id"]))

    return {
        "agent_gender_map": AGENT_GENDER_MAP,
        "global_vs_dominant_gender": {
            gender: finalize_stat_block(block)
            for gender, block in sorted(global_vs_dominant.items())
        },
        "global_vs_presence_gender": {
            gender: finalize_stat_block(block)
            for gender, block in sorted(global_vs_presence.items())
        },
        "players": player_reports,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any], min_matches: int) -> None:
    lines: list[str] = []
    lines.append("Analyse des performances contre le genre lore des agents ennemis")
    lines.append("")
    lines.append("Global - genre dominant ennemi")
    lines.append("")
    for gender, stats in report["global_vs_dominant_gender"].items():
        lines.append(
            f"{gender}: matchs={stats['match_count']} win_rate={stats['win_rate']:.2%} "
            f"score={stats['avg_score']:.1f} K/D/A={stats['avg_kills']:.1f}/{stats['avg_deaths']:.1f}/{stats['avg_assists']:.1f}"
        )
    lines.append("")
    lines.append("Joueurs")
    lines.append("")
    for player in report["players"]:
        if int(player["match_count"]) < min_matches:
            continue
        lines.append(
            f"{player['riot_id']} | matchs={player['match_count']} | "
            f"agents={', '.join(f'{agent} x{count}' for agent, count in player['favorite_agents'][:5])}"
        )
        for gender, stats in player["vs_dominant_gender"].items():
            lines.append(
                f"  {gender}: matchs={stats['match_count']} win_rate={stats['win_rate']:.2%} "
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
