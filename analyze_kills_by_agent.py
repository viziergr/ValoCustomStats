#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse quels agents sont le plus tues par quels joueurs."
    )
    parser.add_argument(
        "--json-dir",
        type=Path,
        default=Path("json"),
        help="Dossier contenant les exports JSON bruts. Par defaut: json",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("kills_by_agent_report.json"),
        help="Fichier JSON de sortie",
    )
    parser.add_argument(
        "--output-txt",
        type=Path,
        default=Path("kills_by_agent_report.txt"),
        help="Fichier texte de sortie",
    )
    parser.add_argument(
        "--min-kills",
        type=int,
        default=3,
        help="Seuil minimal de kills pour apparaitre dans certains resumes texte. Par defaut: 3",
    )
    parser.add_argument(
        "--min-matches",
        type=int,
        default=10,
        help="Nombre minimal de matchs pour garder un joueur dans les classements. Par defaut: 10",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def build_riot_id(entity: dict[str, Any]) -> str:
    name = str(entity.get("name") or "").strip()
    tag = str(entity.get("tag") or "").strip()
    if name and tag:
        return f"{name}#{tag}"
    return name or "Unknown"


def build_agent_lookup(match: dict[str, Any]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for player in match.get("players", []):
        if not isinstance(player, dict):
            continue
        puuid = str(player.get("puuid") or "")
        agent = player.get("agent") if isinstance(player.get("agent"), dict) else {}
        agent_name = str(agent.get("name") or "Unknown")
        if puuid:
            lookup[puuid] = agent_name
    return lookup


def extract_matches_from_export(payload: dict[str, Any]) -> list[dict[str, Any]]:
    body = payload.get("body")
    if not isinstance(body, dict):
        return []
    matches = body.get("data")
    if not isinstance(matches, list):
        return []
    return [match for match in matches if isinstance(match, dict)]


def rounds_in_match(match: dict[str, Any]) -> int:
    rounds = match.get("rounds")
    if isinstance(rounds, list):
        return len(rounds)
    return 0


def build_team_lookup(match: dict[str, Any]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for player in match.get("players", []):
        if not isinstance(player, dict):
            continue
        puuid = str(player.get("puuid") or "")
        team_id = str(player.get("team_id") or "")
        if puuid and team_id:
            lookup[puuid] = team_id
    return lookup


def build_player_identity_lookup(match: dict[str, Any]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for player in match.get("players", []):
        if not isinstance(player, dict):
            continue
        puuid = str(player.get("puuid") or "")
        if puuid:
            lookup[puuid] = build_riot_id(player)
    return lookup


def counter_to_rate_list(kill_counter: Counter[str], round_counter: Counter[str]) -> list[dict[str, Any]]:
    rows = []
    for key, kills in kill_counter.items():
        rounds = int(round_counter.get(key, 0) or 0)
        rows.append(
            {
                "name": key,
                "kills": int(kills),
                "rounds_against": rounds,
                "kills_per_round": (int(kills) / rounds) if rounds > 0 else 0.0,
            }
        )
    rows.sort(key=lambda item: (-item["kills_per_round"], -item["kills"], item["name"]))
    return rows


def build_report(json_dir: Path, min_matches: int) -> dict[str, Any]:
    per_player_vs_agent: dict[str, Counter[str]] = defaultdict(Counter)
    per_player_vs_agent_rounds: dict[str, Counter[str]] = defaultdict(Counter)
    per_agent_killers: dict[str, Counter[str]] = defaultdict(Counter)
    per_agent_killer_rounds: dict[str, Counter[str]] = defaultdict(Counter)
    per_player_total_kills: Counter[str] = Counter()
    per_agent_total_deaths: Counter[str] = Counter()
    per_player_match_count: Counter[str] = Counter()

    for json_file in sorted(json_dir.glob("*.json")):
        try:
            export_payload = load_json(json_file)
        except Exception:
            continue

        for match in extract_matches_from_export(export_payload):
            agent_lookup = build_agent_lookup(match)
            team_lookup = build_team_lookup(match)
            identity_lookup = build_player_identity_lookup(match)
            match_rounds = rounds_in_match(match)

            for riot_id in set(identity_lookup.values()):
                per_player_match_count[riot_id] += 1

            if match_rounds > 0:
                enemy_agents_by_player: dict[str, set[str]] = defaultdict(set)
                players = match.get("players", [])
                if isinstance(players, list):
                    for player in players:
                        if not isinstance(player, dict):
                            continue
                        puuid = str(player.get("puuid") or "")
                        team_id = str(player.get("team_id") or "")
                        if not puuid or not team_id:
                            continue

                        for other in players:
                            if not isinstance(other, dict):
                                continue
                            other_puuid = str(other.get("puuid") or "")
                            other_team = str(other.get("team_id") or "")
                            if not other_puuid or not other_team or other_team == team_id:
                                continue
                            other_agent = other.get("agent") if isinstance(other.get("agent"), dict) else {}
                            enemy_agents_by_player[puuid].add(str(other_agent.get("name") or "Unknown"))

                for puuid, enemy_agents in enemy_agents_by_player.items():
                    riot_id = identity_lookup.get(puuid)
                    if not riot_id:
                        continue
                    for enemy_agent in enemy_agents:
                        per_player_vs_agent_rounds[riot_id][enemy_agent] += match_rounds

                players_by_agent_and_team: dict[str, set[str]] = defaultdict(set)
                for puuid, agent_name in agent_lookup.items():
                    team_id = team_lookup.get(puuid)
                    if not team_id:
                        continue
                    players_by_agent_and_team[agent_name].add(team_id)

                for agent_name, killer_counter in per_agent_killers.items():
                    _ = killer_counter
                for puuid, riot_id in identity_lookup.items():
                    killer_team = team_lookup.get(puuid)
                    if not killer_team:
                        continue
                    for enemy_puuid, enemy_agent in agent_lookup.items():
                        enemy_team = team_lookup.get(enemy_puuid)
                        if not enemy_team or enemy_team == killer_team:
                            continue
                        per_agent_killer_rounds[enemy_agent][riot_id] += match_rounds

            for kill_event in match.get("kills", []):
                if not isinstance(kill_event, dict):
                    continue
                killer = kill_event.get("killer")
                victim = kill_event.get("victim")
                if not isinstance(killer, dict) or not isinstance(victim, dict):
                    continue

                killer_puuid = str(killer.get("puuid") or "")
                victim_puuid = str(victim.get("puuid") or "")
                if not killer_puuid or not victim_puuid:
                    continue
                if killer_puuid == victim_puuid:
                    continue

                killer_riot_id = build_riot_id(killer)
                victim_agent = agent_lookup.get(victim_puuid, "Unknown")

                per_player_vs_agent[killer_riot_id][victim_agent] += 1
                per_agent_killers[victim_agent][killer_riot_id] += 1
                per_player_total_kills[killer_riot_id] += 1
                per_agent_total_deaths[victim_agent] += 1

    player_reports = []
    for riot_id, counter in per_player_vs_agent.items():
        if int(per_player_match_count[riot_id]) < min_matches:
            continue
        top_killed_agents = counter_to_rate_list(counter, per_player_vs_agent_rounds[riot_id])
        player_reports.append(
            {
                "riot_id": riot_id,
                "match_count": int(per_player_match_count[riot_id]),
                "total_kills": per_player_total_kills[riot_id],
                "top_killed_agents": top_killed_agents,
                "most_killed_agent": max(counter.items(), key=lambda item: item[1]) if counter else None,
                "best_kills_per_round_agent": top_killed_agents[0] if top_killed_agents else None,
            }
        )
    player_reports.sort(key=lambda item: (-item["total_kills"], item["riot_id"]))

    allowed_players = {player["riot_id"] for player in player_reports}

    agent_reports = []
    for agent_name, counter in per_agent_killers.items():
        filtered_kill_counter = Counter({
            riot_id: kills for riot_id, kills in counter.items() if riot_id in allowed_players
        })
        filtered_round_counter = Counter({
            riot_id: rounds for riot_id, rounds in per_agent_killer_rounds[agent_name].items() if riot_id in allowed_players
        })
        if not filtered_kill_counter:
            continue
        top_killers = counter_to_rate_list(filtered_kill_counter, filtered_round_counter)
        agent_reports.append(
            {
                "agent": agent_name,
                "total_deaths": per_agent_total_deaths[agent_name],
                "top_killers": top_killers,
                "most_common_killer": max(filtered_kill_counter.items(), key=lambda item: item[1]) if filtered_kill_counter else None,
                "most_efficient_killer": top_killers[0] if top_killers else None,
            }
        )
    agent_reports.sort(key=lambda item: (-item["total_deaths"], item["agent"]))

    return {
        "players": player_reports,
        "agents": agent_reports,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any], min_kills: int) -> None:
    lines: list[str] = []
    lines.append("Kills par joueur et par agent")
    lines.append("")
    lines.append("Top joueurs -> agents les plus tues")
    lines.append("")

    for player in report["players"]:
        if int(player["total_kills"]) < min_kills:
            continue
        most_killed = player.get("most_killed_agent")
        best_rate = player.get("best_kills_per_round_agent")
        lines.append(
            f"{player['riot_id']} | kills={player['total_kills']} | agent le plus tue="
            f"{most_killed[0]} x{most_killed[1]}" if most_killed else f"{player['riot_id']} | kills={player['total_kills']}"
        )
        if best_rate:
            lines.append(
                f"  meilleur ratio: {best_rate['name']} | kills={best_rate['kills']} | "
                f"rounds={best_rate['rounds_against']} | kills/round={best_rate['kills_per_round']:.4f}"
            )
        top_agents = ", ".join(
            f"{item['name']} x{item['kills']} ({item['kills_per_round']:.3f}/round)"
            for item in player["top_killed_agents"][:8]
        )
        lines.append(f"  top agents tues: {top_agents}")
        lines.append("")

    lines.append("Top agents -> joueurs qui les tuent le plus")
    lines.append("")

    for agent in report["agents"]:
        if int(agent["total_deaths"]) < min_kills:
            continue
        top_killer = agent.get("most_common_killer")
        efficient_killer = agent.get("most_efficient_killer")
        lines.append(
            f"{agent['agent']} | morts enregistrees={agent['total_deaths']} | top killer="
            f"{top_killer[0]} x{top_killer[1]}" if top_killer else f"{agent['agent']} | morts enregistrees={agent['total_deaths']}"
        )
        if efficient_killer:
            lines.append(
                f"  meilleur ratio: {efficient_killer['name']} | kills={efficient_killer['kills']} | "
                f"rounds={efficient_killer['rounds_against']} | kills/round={efficient_killer['kills_per_round']:.4f}"
            )
        top_killers = ", ".join(
            f"{item['name']} x{item['kills']} ({item['kills_per_round']:.3f}/round)"
            for item in agent["top_killers"][:8]
        )
        lines.append(f"  top killers: {top_killers}")
        lines.append("")

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.json_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.json_dir}")

    report = build_report(args.json_dir, args.min_matches)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report, args.min_kills)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs analyses: {len(report['players'])}")
    print(f"Agents analyses: {len(report['agents'])}")


if __name__ == "__main__":
    main()
