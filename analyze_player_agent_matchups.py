#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse les performances d'un joueur lorsqu'il joue un agent, contre les agents ennemis et round par round."
    )
    parser.add_argument("--json-dir", type=Path, default=Path("json"))
    parser.add_argument("--output-json", type=Path, default=Path("player_agent_matchups_report.json"))
    parser.add_argument("--output-txt", type=Path, default=Path("player_agent_matchups_report.txt"))
    parser.add_argument("--min-matches", type=int, default=5)
    parser.add_argument("--min-rounds-vs-agent", type=int, default=50)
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
    return f"{name}#{tag}" if name and tag else name or "Unknown"


def build_player_lookups(match: dict[str, Any]) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    riot_by_puuid = {}
    team_by_puuid = {}
    agent_by_puuid = {}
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


def empty_vs_block() -> dict[str, float]:
    return {
        "rounds_against": 0.0,
        "damage": 0.0,
        "kills": 0.0,
        "assists": 0.0,
        "impact_rounds": 0.0,
        "team_damage_against_agent": 0.0,
    }


def empty_round_block() -> dict[str, float]:
    return {
        "match_count": 0.0,
        "round_count": 0.0,
        "score_total": 0.0,
        "kills_total": 0.0,
        "headshots_total": 0.0,
        "bodyshots_total": 0.0,
        "legshots_total": 0.0,
        "damage_total": 0.0,
        "ability_grenade_total": 0.0,
        "ability_1_total": 0.0,
        "ability_2_total": 0.0,
        "ultimate_total": 0.0,
        "zero_rounds": 0.0,
    }


def chi_square_2x2(a: float, b: float, c: float, d: float) -> dict[str, float]:
    total = a + b + c + d
    if total <= 0:
        return {
            "chi_square": 0.0,
            "p_value": 1.0,
            "phi": 0.0,
            "expected_min": 0.0,
        }

    row1 = a + b
    row2 = c + d
    col1 = a + c
    col2 = b + d
    expected = [
        (row1 * col1) / total if total else 0.0,
        (row1 * col2) / total if total else 0.0,
        (row2 * col1) / total if total else 0.0,
        (row2 * col2) / total if total else 0.0,
    ]

    chi_square = 0.0
    observed = [a, b, c, d]
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi_square += ((obs - exp) ** 2) / exp

    # For df=1, the survival function has a closed form.
    p_value = math.erfc(math.sqrt(chi_square / 2.0)) if chi_square > 0 else 1.0
    phi = math.sqrt(chi_square / total) if total > 0 else 0.0
    if (a * d) < (b * c):
        phi *= -1.0

    return {
        "chi_square": chi_square,
        "p_value": p_value,
        "phi": phi,
        "expected_min": min(expected) if expected else 0.0,
    }


def classify_significance(p_value: float, expected_min: float, rounds_against: float) -> str:
    if rounds_against < 30:
        return "echantillon trop faible"
    if expected_min < 5:
        return "test fragile"
    if p_value < 0.01:
        return "signal tres solide"
    if p_value < 0.05:
        return "signal probable"
    return "non concluant"


def classify_effect_size(phi: float) -> str:
    magnitude = abs(phi)
    if magnitude < 0.10:
        return "effet minime"
    if magnitude < 0.30:
        return "effet faible"
    if magnitude < 0.50:
        return "effet moyen"
    return "effet fort"


def build_report(json_dir: Path, min_matches: int, min_rounds_vs_agent: int) -> dict[str, Any]:
    vs_agent_stats: dict[tuple[str, str], dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(empty_vs_block))
    round_profiles: dict[tuple[str, str], dict[str, float]] = defaultdict(empty_round_block)

    for json_file in sorted(json_dir.glob("*.json")):
        try:
            payload = load_json(json_file)
        except Exception:
            continue

        for match in extract_matches_from_export(payload):
            riot_by_puuid, team_by_puuid, agent_by_puuid = build_player_lookups(match)
            rounds = match.get("rounds", [])
            if not isinstance(rounds, list):
                rounds = []

            players = match.get("players", [])
            if not isinstance(players, list):
                players = []

            for player in players:
                if not isinstance(player, dict):
                    continue
                puuid = str(player.get("puuid") or "")
                riot_id = riot_by_puuid.get(puuid)
                played_agent = agent_by_puuid.get(puuid, "Unknown")
                player_team = team_by_puuid.get(puuid, "")
                if not riot_id or not player_team:
                    continue

                key = (riot_id, played_agent)
                round_profiles[key]["match_count"] += 1

                enemy_agent_set = {
                    agent_by_puuid.get(other_puuid, "Unknown")
                    for other_puuid, other_team in team_by_puuid.items()
                    if other_team != player_team
                }
                for enemy_agent in enemy_agent_set:
                    vs_agent_stats[key][enemy_agent]["rounds_against"] += len(rounds)

            for round_data in rounds:
                if not isinstance(round_data, dict):
                    continue

                team_damage_to_agent: dict[tuple[str, str], float] = defaultdict(float)
                impact_agents_by_player: dict[tuple[str, str], set[str]] = defaultdict(set)

                for player_round in round_data.get("stats", []):
                    if not isinstance(player_round, dict):
                        continue
                    player_entity = player_round.get("player")
                    if not isinstance(player_entity, dict):
                        continue

                    puuid = str(player_entity.get("puuid") or "")
                    riot_id = riot_by_puuid.get(puuid)
                    played_agent = agent_by_puuid.get(puuid, "Unknown")
                    player_team = team_by_puuid.get(puuid, "")
                    if not riot_id or not player_team:
                        continue

                    key = (riot_id, played_agent)
                    stats = player_round.get("stats") if isinstance(player_round.get("stats"), dict) else {}
                    ability_casts = player_round.get("ability_casts") if isinstance(player_round.get("ability_casts"), dict) else {}
                    damage_events = player_round.get("damage_events") if isinstance(player_round.get("damage_events"), list) else []

                    round_profiles[key]["round_count"] += 1
                    round_profiles[key]["score_total"] += float(stats.get("score", 0) or 0)
                    round_profiles[key]["kills_total"] += float(stats.get("kills", 0) or 0)
                    round_profiles[key]["headshots_total"] += float(stats.get("headshots", 0) or 0)
                    round_profiles[key]["bodyshots_total"] += float(stats.get("bodyshots", 0) or 0)
                    round_profiles[key]["legshots_total"] += float(stats.get("legshots", 0) or 0)
                    round_profiles[key]["ability_grenade_total"] += float(ability_casts.get("grenade", 0) or 0)
                    round_profiles[key]["ability_1_total"] += float(ability_casts.get("ability_1", 0) or 0)
                    round_profiles[key]["ability_2_total"] += float(ability_casts.get("ability_2", 0) or 0)
                    round_profiles[key]["ultimate_total"] += float(ability_casts.get("ultimate", 0) or 0)
                    round_profiles[key]["zero_rounds"] += 1 if float(stats.get("score", 0) or 0) <= 0 else 0

                    for damage_event in damage_events:
                        if not isinstance(damage_event, dict):
                            continue
                        victim = damage_event.get("player")
                        if not isinstance(victim, dict):
                            continue
                        victim_puuid = str(victim.get("puuid") or "")
                        victim_team = team_by_puuid.get(victim_puuid, "")
                        if not victim_puuid or victim_team == player_team:
                            continue
                        victim_agent = agent_by_puuid.get(victim_puuid, "Unknown")
                        damage = float(damage_event.get("damage", 0) or 0)
                        vs_agent_stats[key][victim_agent]["damage"] += damage
                        round_profiles[key]["damage_total"] += damage
                        team_damage_to_agent[(player_team, victim_agent)] += damage

                for kill_event in match.get("kills", []):
                    if not isinstance(kill_event, dict):
                        continue
                    round_number = int(kill_event.get("round", -1) or -1)
                    if round_number != int(round_data.get("id", -999) or -999):
                        continue
                    killer = kill_event.get("killer")
                    victim = kill_event.get("victim")
                    if not isinstance(killer, dict) or not isinstance(victim, dict):
                        continue
                    killer_puuid = str(killer.get("puuid") or "")
                    victim_puuid = str(victim.get("puuid") or "")
                    if not killer_puuid or not victim_puuid or killer_puuid == victim_puuid:
                        continue
                    killer_team = team_by_puuid.get(killer_puuid, "")
                    killer_riot = riot_by_puuid.get(killer_puuid)
                    killer_agent = agent_by_puuid.get(killer_puuid, "Unknown")
                    victim_agent = agent_by_puuid.get(victim_puuid, "Unknown")
                    if killer_riot and killer_team:
                        vs_agent_stats[(killer_riot, killer_agent)][victim_agent]["kills"] += 1
                        impact_agents_by_player[(killer_riot, killer_agent)].add(victim_agent)
                    for assistant in kill_event.get("assistants", []):
                        if not isinstance(assistant, dict):
                            continue
                        assistant_puuid = str(assistant.get("puuid") or "")
                        assistant_team = team_by_puuid.get(assistant_puuid, "")
                        assistant_riot = riot_by_puuid.get(assistant_puuid)
                        assistant_agent = agent_by_puuid.get(assistant_puuid, "Unknown")
                        if assistant_riot and assistant_team and assistant_team == killer_team:
                            vs_agent_stats[(assistant_riot, assistant_agent)][victim_agent]["assists"] += 1
                            impact_agents_by_player[(assistant_riot, assistant_agent)].add(victim_agent)

                for key, impacted_agents in impact_agents_by_player.items():
                    for enemy_agent in impacted_agents:
                        vs_agent_stats[key][enemy_agent]["impact_rounds"] += 1

                for (team_name, enemy_agent), team_damage in team_damage_to_agent.items():
                    for puuid, player_team in team_by_puuid.items():
                        if player_team != team_name:
                            continue
                        riot_id = riot_by_puuid.get(puuid)
                        played_agent = agent_by_puuid.get(puuid, "Unknown")
                        if riot_id:
                            vs_agent_stats[(riot_id, played_agent)][enemy_agent]["team_damage_against_agent"] += team_damage

    results = []
    for (riot_id, played_agent), enemy_stats in vs_agent_stats.items():
        profile = round_profiles[(riot_id, played_agent)]
        if int(profile["match_count"]) < min_matches:
            continue

        vs_rows = []
        for enemy_agent, stats in enemy_stats.items():
            rounds_against = float(stats["rounds_against"])
            if rounds_against < min_rounds_vs_agent:
                continue
            damage = float(stats["damage"])
            team_damage = float(stats["team_damage_against_agent"])
            impact_rounds = float(stats["impact_rounds"])
            vs_rows.append(
                {
                    "enemy_agent": enemy_agent,
                    "rounds_against": int(rounds_against),
                    "damage": damage,
                    "kills": int(stats["kills"]),
                    "assists": int(stats["assists"]),
                    "impact_rounds": int(impact_rounds),
                    "damage_per_round": damage / rounds_against if rounds_against else 0.0,
                    "kills_per_round": float(stats["kills"]) / rounds_against if rounds_against else 0.0,
                    "assists_per_round": float(stats["assists"]) / rounds_against if rounds_against else 0.0,
                    "kill_or_assist_per_round": float(stats["kills"] + stats["assists"]) / rounds_against if rounds_against else 0.0,
                    "impact_round_rate": impact_rounds / rounds_against if rounds_against else 0.0,
                    "team_damage_share": damage / team_damage if team_damage > 0 else 0.0,
                }
            )
        vs_rows.sort(key=lambda row: (-row["damage_per_round"], -row["kill_or_assist_per_round"], row["enemy_agent"]))

        total_rounds = sum(float(row["rounds_against"]) for row in vs_rows)
        total_impact_rounds = sum(float(row["impact_rounds"]) for row in vs_rows)
        for row in vs_rows:
            selected_rounds = float(row["rounds_against"])
            selected_impacts = float(row["impact_rounds"])
            other_rounds = max(total_rounds - selected_rounds, 0.0)
            other_impacts = max(total_impact_rounds - selected_impacts, 0.0)
            test = chi_square_2x2(
                selected_impacts,
                max(selected_rounds - selected_impacts, 0.0),
                other_impacts,
                max(other_rounds - other_impacts, 0.0),
            )
            row["chi_square"] = test["chi_square"]
            row["p_value"] = test["p_value"]
            row["phi"] = test["phi"]
            row["expected_min"] = test["expected_min"]
            row["significance_label"] = classify_significance(
                test["p_value"],
                test["expected_min"],
                selected_rounds,
            )
            row["effect_size_label"] = classify_effect_size(test["phi"])

        round_count = float(profile["round_count"]) or 1.0
        total_shots = profile["headshots_total"] + profile["bodyshots_total"] + profile["legshots_total"]
        results.append(
            {
                "riot_id": riot_id,
                "played_agent": played_agent,
                "match_count": int(profile["match_count"]),
                "round_count": int(profile["round_count"]),
                "avg_round_score": profile["score_total"] / round_count,
                "avg_round_kills": profile["kills_total"] / round_count,
                "damage_per_round_overall": profile["damage_total"] / round_count,
                "zero_round_rate": profile["zero_rounds"] / round_count,
                "headshot_rate": (profile["headshots_total"] / total_shots) if total_shots > 0 else 0.0,
                "avg_grenade_casts": profile["ability_grenade_total"] / round_count,
                "avg_ability_1_casts": profile["ability_1_total"] / round_count,
                "avg_ability_2_casts": profile["ability_2_total"] / round_count,
                "avg_ultimate_casts": profile["ultimate_total"] / round_count,
                "vs_enemy_agents": vs_rows,
                "best_enemy_matchup": vs_rows[0] if vs_rows else None,
            }
        )

    results.sort(key=lambda item: (-item["match_count"], item["riot_id"], item["played_agent"]))
    return {
        "min_matches": min_matches,
        "min_rounds_vs_agent": min_rounds_vs_agent,
        "profiles": results,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("Profils joueur + agent joué")
    lines.append(f"Filtres: min_matches={report['min_matches']}, min_rounds_vs_agent={report['min_rounds_vs_agent']}")
    lines.append("")

    for profile in report["profiles"]:
        lines.append(
            f"{profile['riot_id']} en {profile['played_agent']} | matchs={profile['match_count']} | rounds={profile['round_count']}"
        )
        lines.append(
            f"  round_score={profile['avg_round_score']:.1f} | round_kills={profile['avg_round_kills']:.3f} | "
            f"damage/round={profile['damage_per_round_overall']:.2f} | zero_round_rate={profile['zero_round_rate']:.2%} | hs_rate={profile['headshot_rate']:.2%}"
        )
        lines.append(
            f"  casts/round: grenade={profile['avg_grenade_casts']:.3f}, a1={profile['avg_ability_1_casts']:.3f}, "
            f"a2={profile['avg_ability_2_casts']:.3f}, ult={profile['avg_ultimate_casts']:.3f}"
        )
        if profile["best_enemy_matchup"]:
            best = profile["best_enemy_matchup"]
            lines.append(
                f"  meilleur matchup ennemi: {best['enemy_agent']} | damage/round={best['damage_per_round']:.2f} | "
                f"K+A/round={best['kill_or_assist_per_round']:.3f}"
            )
        for row in profile["vs_enemy_agents"][:8]:
            lines.append(
                f"  vs {row['enemy_agent']}: rounds={row['rounds_against']} damage/round={row['damage_per_round']:.2f} "
                f"K+A/round={row['kill_or_assist_per_round']:.3f} impact_round_rate={row['impact_round_rate']:.3f} "
                f"share={row['team_damage_share']:.2%} p={row['p_value']:.4f} "
                f"({row['significance_label']}, {row['effect_size_label']})"
            )
        lines.append("")

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.json_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.json_dir}")
    report = build_report(args.json_dir, args.min_matches, args.min_rounds_vs_agent)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report)
    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Profils analyses: {len(report['profiles'])}")


if __name__ == "__main__":
    main()
