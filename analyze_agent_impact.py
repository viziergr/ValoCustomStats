#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse l'impact contre chaque agent ennemi: degats, kills, assists et part des degats d'equipe."
    )
    parser.add_argument(
        "--json-dir",
        type=Path,
        default=Path("json"),
        help="Dossier des exports JSON bruts. Par defaut: json",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("agent_impact_report.json"),
        help="Fichier JSON de sortie",
    )
    parser.add_argument(
        "--output-txt",
        type=Path,
        default=Path("agent_impact_report.txt"),
        help="Fichier texte de sortie",
    )
    parser.add_argument(
        "--min-matches",
        type=int,
        default=10,
        help="Nombre minimal de matchs pour garder un joueur dans le rapport. Par defaut: 10",
    )
    parser.add_argument(
        "--min-rounds-against",
        type=int,
        default=100,
        help="Nombre minimal de rounds contre un agent pour afficher un ratio fiable. Par defaut: 100",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def extract_matches_from_export(payload: dict[str, Any]) -> list[dict[str, Any]]:
    body = payload.get("body")
    if not isinstance(body, dict):
        return []
    data = body.get("data")
    if not isinstance(data, list):
        return []
    return [match for match in data if isinstance(match, dict)]


def build_riot_id(entity: dict[str, Any]) -> str:
    name = str(entity.get("name") or "").strip()
    tag = str(entity.get("tag") or "").strip()
    if name and tag:
        return f"{name}#{tag}"
    return name or "Unknown"


def build_player_lookup(match: dict[str, Any]) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    riot_by_puuid: dict[str, str] = {}
    team_by_puuid: dict[str, str] = {}
    agent_by_puuid: dict[str, str] = {}

    for player in match.get("players", []):
        if not isinstance(player, dict):
            continue
        puuid = str(player.get("puuid") or "")
        if not puuid:
            continue
        riot_by_puuid[puuid] = build_riot_id(player)
        team_by_puuid[puuid] = str(player.get("team_id") or "")
        agent = player.get("agent") if isinstance(player.get("agent"), dict) else {}
        agent_by_puuid[puuid] = str(agent.get("name") or "Unknown")

    return riot_by_puuid, team_by_puuid, agent_by_puuid


def rounds_in_match(match: dict[str, Any]) -> int:
    rounds = match.get("rounds")
    if isinstance(rounds, list):
        return len(rounds)
    return 0


def empty_stat_block() -> dict[str, float]:
    return {
        "kills": 0.0,
        "assists": 0.0,
        "damage": 0.0,
        "rounds_against": 0.0,
        "team_damage_against_agent": 0.0,
    }


def build_report(json_dir: Path, min_matches: int, min_rounds_against: int) -> dict[str, Any]:
    per_player_agent_stats: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(empty_stat_block))
    player_match_count: Counter[str] = Counter()

    for json_file in sorted(json_dir.glob("*.json")):
        try:
            payload = load_json(json_file)
        except Exception:
            continue

        for match in extract_matches_from_export(payload):
            riot_by_puuid, team_by_puuid, agent_by_puuid = build_player_lookup(match)
            match_rounds = rounds_in_match(match)
            if not riot_by_puuid:
                continue

            for riot_id in set(riot_by_puuid.values()):
                player_match_count[riot_id] += 1

            enemy_agents_by_player: dict[str, set[str]] = defaultdict(set)
            for puuid, riot_id in riot_by_puuid.items():
                player_team = team_by_puuid.get(puuid, "")
                for other_puuid, other_team in team_by_puuid.items():
                    if other_team and other_team != player_team:
                        enemy_agents_by_player[puuid].add(agent_by_puuid.get(other_puuid, "Unknown"))

            if match_rounds > 0:
                for puuid, enemy_agents in enemy_agents_by_player.items():
                    riot_id = riot_by_puuid[puuid]
                    for enemy_agent in enemy_agents:
                        per_player_agent_stats[riot_id][enemy_agent]["rounds_against"] += match_rounds

            team_damage_to_agent: dict[tuple[str, str], float] = defaultdict(float)

            for round_data in match.get("rounds", []):
                if not isinstance(round_data, dict):
                    continue
                for player_round in round_data.get("stats", []):
                    if not isinstance(player_round, dict):
                        continue
                    player_entity = player_round.get("player")
                    if not isinstance(player_entity, dict):
                        continue
                    attacker_puuid = str(player_entity.get("puuid") or "")
                    attacker_riot = riot_by_puuid.get(attacker_puuid)
                    attacker_team = team_by_puuid.get(attacker_puuid, "")
                    if not attacker_riot:
                        continue

                    for damage_event in player_round.get("damage_events", []):
                        if not isinstance(damage_event, dict):
                            continue
                        victim = damage_event.get("player")
                        if not isinstance(victim, dict):
                            continue
                        victim_puuid = str(victim.get("puuid") or "")
                        victim_team = team_by_puuid.get(victim_puuid, "")
                        if not victim_puuid or victim_team == attacker_team:
                            continue

                        victim_agent = agent_by_puuid.get(victim_puuid, "Unknown")
                        damage = float(damage_event.get("damage", 0) or 0)
                        per_player_agent_stats[attacker_riot][victim_agent]["damage"] += damage
                        team_damage_to_agent[(attacker_team, victim_agent)] += damage

            for kill_event in match.get("kills", []):
                if not isinstance(kill_event, dict):
                    continue
                killer = kill_event.get("killer")
                victim = kill_event.get("victim")
                if not isinstance(killer, dict) or not isinstance(victim, dict):
                    continue

                killer_puuid = str(killer.get("puuid") or "")
                victim_puuid = str(victim.get("puuid") or "")
                if not killer_puuid or not victim_puuid or killer_puuid == victim_puuid:
                    continue

                killer_riot = riot_by_puuid.get(killer_puuid)
                killer_team = team_by_puuid.get(killer_puuid, "")
                victim_agent = agent_by_puuid.get(victim_puuid, "Unknown")
                if killer_riot:
                    per_player_agent_stats[killer_riot][victim_agent]["kills"] += 1

                for assistant in kill_event.get("assistants", []):
                    if not isinstance(assistant, dict):
                        continue
                    assistant_puuid = str(assistant.get("puuid") or "")
                    assistant_riot = riot_by_puuid.get(assistant_puuid)
                    assistant_team = team_by_puuid.get(assistant_puuid, "")
                    if assistant_riot and assistant_team and assistant_team == killer_team:
                        per_player_agent_stats[assistant_riot][victim_agent]["assists"] += 1

            for riot_id, stats_by_agent in per_player_agent_stats.items():
                player_team = None
                for puuid, candidate_riot in riot_by_puuid.items():
                    if candidate_riot == riot_id:
                        player_team = team_by_puuid.get(puuid, "")
                        break
                if not player_team:
                    continue
                for agent_name, stats in stats_by_agent.items():
                    team_total_damage = team_damage_to_agent.get((player_team, agent_name), 0.0)
                    if team_total_damage > 0:
                        stats["team_damage_against_agent"] += team_total_damage

    player_reports = []
    for riot_id, match_count in player_match_count.items():
        if int(match_count) < min_matches:
            continue

        agent_rows = []
        for agent_name, stats in per_player_agent_stats[riot_id].items():
            rounds_against = float(stats["rounds_against"])
            if rounds_against < min_rounds_against:
                continue
            damage = float(stats["damage"])
            team_damage = float(stats["team_damage_against_agent"])
            row = {
                "agent": agent_name,
                "kills": int(stats["kills"]),
                "assists": int(stats["assists"]),
                "damage": damage,
                "rounds_against": int(rounds_against),
                "kills_per_round": damage_safe_divide(float(stats["kills"]), rounds_against),
                "assists_per_round": damage_safe_divide(float(stats["assists"]), rounds_against),
                "damage_per_round": damage_safe_divide(damage, rounds_against),
                "kill_or_assist_per_round": damage_safe_divide(float(stats["kills"] + stats["assists"]), rounds_against),
                "team_damage_share": damage_safe_divide(damage, team_damage),
            }
            agent_rows.append(row)

        agent_rows.sort(key=lambda item: (-item["damage_per_round"], -item["kill_or_assist_per_round"], item["agent"]))
        player_reports.append(
            {
                "riot_id": riot_id,
                "match_count": int(match_count),
                "agent_impact": agent_rows,
                "best_damage_per_round_agent": agent_rows[0] if agent_rows else None,
                "best_team_damage_share_agent": max(agent_rows, key=lambda item: item["team_damage_share"]) if agent_rows else None,
            }
        )

    player_reports.sort(key=lambda item: (-item["match_count"], item["riot_id"]))
    return {
        "min_matches": min_matches,
        "min_rounds_against": min_rounds_against,
        "players": player_reports,
    }


def damage_safe_divide(left: float, right: float) -> float:
    return left / right if right > 0 else 0.0


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("Impact contre agent")
    lines.append(f"Filtres: min_matches={report['min_matches']}, min_rounds_against={report['min_rounds_against']}")
    lines.append("")

    for player in report["players"]:
        lines.append(f"{player['riot_id']} | matchs={player['match_count']}")
        best_dpr = player.get("best_damage_per_round_agent")
        best_share = player.get("best_team_damage_share_agent")
        if best_dpr:
            lines.append(
                f"  meilleur damage/round: {best_dpr['agent']} | damage/round={best_dpr['damage_per_round']:.2f} | "
                f"K+A/round={best_dpr['kill_or_assist_per_round']:.3f}"
            )
        if best_share:
            lines.append(
                f"  meilleure part des degats equipe: {best_share['agent']} | share={best_share['team_damage_share']:.2%}"
            )
        for row in player["agent_impact"][:10]:
            lines.append(
                f"  {row['agent']}: rounds={row['rounds_against']} damage/round={row['damage_per_round']:.2f} "
                f"kills/round={row['kills_per_round']:.3f} assists/round={row['assists_per_round']:.3f} "
                f"K+A/round={row['kill_or_assist_per_round']:.3f} share={row['team_damage_share']:.2%}"
            )
        lines.append("")

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.json_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.json_dir}")

    report = build_report(args.json_dir, args.min_matches, args.min_rounds_against)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs analyses: {len(report['players'])}")


if __name__ == "__main__":
    main()
