#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


WEAPON_PRICES: dict[str, int] = {
    "Classic": 0,
    "Shorty": 150,
    "Frenzy": 450,
    "Ghost": 500,
    "Sheriff": 800,
    "Stinger": 1100,
    "Spectre": 1600,
    "Bucky": 850,
    "Judge": 1850,
    "Bulldog": 2050,
    "Guardian": 2250,
    "Phantom": 2900,
    "Vandal": 2900,
    "Marshal": 950,
    "Outlaw": 2400,
    "Operator": 4700,
    "Ares": 1600,
    "Odin": 3200,
    "Knife": 0,
    "Melee": 0,
    "Tactical Knife": 0,
    "Golden Gun": 0,
    "Unknown": 0,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse les armes dans les exports JSON Valorant: usage, kills, degats estimes et efficacite economique."
    )
    parser.add_argument("--json-dir", type=Path, default=Path("json"))
    parser.add_argument("--output-json", type=Path, default=Path("weapon_stats_report.json"))
    parser.add_argument("--output-txt", type=Path, default=Path("weapon_stats_report.txt"))
    parser.add_argument(
        "--min-rounds",
        type=int,
        default=30,
        help="Nombre minimal de rounds equipes pour apparaitre dans les classements d'efficacite. Par defaut: 30",
    )
    parser.add_argument(
        "--min-estimated-damage",
        type=float,
        default=1000.0,
        help="Degats estimes minimaux pour apparaitre dans les classements d'efficacite. Par defaut: 1000",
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


def empty_weapon_stats() -> dict[str, Any]:
    return {
        "rounds_equipped": 0,
        "estimated_damage": 0.0,
        "kills": 0,
        "total_estimated_cost": 0,
        "total_loadout_value": 0,
        "matches_seen": set(),
        "players_seen": set(),
    }


def normalize_weapon_name(value: Any) -> str:
    if not isinstance(value, str):
        return "Unknown"
    clean = value.strip()
    return clean or "Unknown"


def build_report(json_dir: Path, min_rounds: int, min_estimated_damage: float) -> dict[str, Any]:
    weapon_stats: dict[str, dict[str, Any]] = defaultdict(empty_weapon_stats)
    match_count = 0

    for json_file in sorted(json_dir.glob("*.json")):
        try:
            payload = load_json(json_file)
        except Exception:
            continue

        for match in extract_matches_from_export(payload):
            match_count += 1
            match_id = str(
                (
                    (match.get("metadata") or {}).get("match_id")
                    if isinstance(match.get("metadata"), dict)
                    else match.get("match_id")
                )
                or f"match_{match_count}"
            )
            rounds = match.get("rounds", [])
            if not isinstance(rounds, list):
                rounds = []

            kills_by_round: dict[int, list[dict[str, Any]]] = defaultdict(list)
            for kill in match.get("kills", []):
                if not isinstance(kill, dict):
                    continue
                round_id = int(kill.get("round", -1) or -1)
                kills_by_round[round_id].append(kill)

            for round_index, round_data in enumerate(rounds):
                if not isinstance(round_data, dict):
                    continue
                round_id = int(round_data.get("id", round_index) or round_index)
                for player_round in round_data.get("stats", []):
                    if not isinstance(player_round, dict):
                        continue
                    player = player_round.get("player")
                    if not isinstance(player, dict):
                        continue
                    puuid = str(player.get("puuid") or "")
                    economy = player_round.get("economy")
                    if not isinstance(economy, dict):
                        continue
                    weapon = economy.get("weapon")
                    weapon_name = "Unknown"
                    if isinstance(weapon, dict):
                        weapon_name = normalize_weapon_name(weapon.get("name"))

                    stats = weapon_stats[weapon_name]
                    stats["rounds_equipped"] += 1
                    stats["matches_seen"].add(match_id)
                    if puuid:
                        stats["players_seen"].add(puuid)

                    loadout_value = int(economy.get("loadout_value", 0) or 0)
                    stats["total_loadout_value"] += loadout_value

                    price = WEAPON_PRICES.get(weapon_name, 0)
                    stats["total_estimated_cost"] += price

                    damage_events = player_round.get("damage_events", [])
                    if isinstance(damage_events, list):
                        stats["estimated_damage"] += sum(
                            float(event.get("damage", 0) or 0)
                            for event in damage_events
                            if isinstance(event, dict)
                        )

                for kill in kills_by_round.get(round_id, []):
                    weapon = kill.get("weapon")
                    weapon_name = "Unknown"
                    if isinstance(weapon, dict):
                        weapon_name = normalize_weapon_name(weapon.get("name"))
                    weapon_stats[weapon_name]["kills"] += 1
                    weapon_stats[weapon_name]["matches_seen"].add(match_id)

    rows: list[dict[str, Any]] = []
    for weapon_name, stats in weapon_stats.items():
        rounds_equipped = int(stats["rounds_equipped"])
        estimated_damage = float(stats["estimated_damage"])
        total_estimated_cost = int(stats["total_estimated_cost"])
        row = {
            "weapon": weapon_name,
            "price": WEAPON_PRICES.get(weapon_name, 0),
            "rounds_equipped": rounds_equipped,
            "kills": int(stats["kills"]),
            "estimated_damage": estimated_damage,
            "total_estimated_cost": total_estimated_cost,
            "avg_loadout_value": (float(stats["total_loadout_value"]) / rounds_equipped) if rounds_equipped else 0.0,
            "damage_per_round_equipped": (estimated_damage / rounds_equipped) if rounds_equipped else 0.0,
            "kills_per_round_equipped": (float(stats["kills"]) / rounds_equipped) if rounds_equipped else 0.0,
            "credits_per_estimated_damage": (total_estimated_cost / estimated_damage) if estimated_damage > 0 else None,
            "estimated_damage_per_1000_credits": (estimated_damage / total_estimated_cost * 1000.0)
            if total_estimated_cost > 0
            else None,
            "match_count": len(stats["matches_seen"]),
            "player_count": len(stats["players_seen"]),
        }
        rows.append(row)

    rows.sort(key=lambda item: (-item["rounds_equipped"], item["weapon"]))

    eligible_efficiency_rows = [
        row
        for row in rows
        if row["rounds_equipped"] >= min_rounds
        and row["estimated_damage"] >= min_estimated_damage
        and row["credits_per_estimated_damage"] is not None
        and math.isfinite(float(row["credits_per_estimated_damage"]))
    ]

    return {
        "methodology": {
            "purchase_proxy": "Le script mesure surtout l'arme equipee au debut du round, pas un achat strictement confirme.",
            "damage_proxy": "Les degats sont estimes a partir des damage_events du round attribues a l'arme equipee. Cela peut inclure un peu de bruit (capacites, situations particulières).",
            "efficiency_metric": "credits_per_estimated_damage = prix catalogue de l'arme x rounds equipes / degats estimes",
        },
        "filters": {
            "min_rounds_for_efficiency": min_rounds,
            "min_estimated_damage_for_efficiency": min_estimated_damage,
        },
        "match_count": match_count,
        "weapons": rows,
        "most_equipped_weapons": sorted(rows, key=lambda item: (-item["rounds_equipped"], item["weapon"]))[:10],
        "highest_kill_weapons": sorted(rows, key=lambda item: (-item["kills"], item["weapon"]))[:10],
        "highest_estimated_damage_weapons": sorted(rows, key=lambda item: (-item["estimated_damage"], item["weapon"]))[:10],
        "least_efficient_weapons": sorted(
            eligible_efficiency_rows,
            key=lambda item: (-float(item["credits_per_estimated_damage"]), item["weapon"]),
        )[:10],
        "most_efficient_weapons": sorted(
            eligible_efficiency_rows,
            key=lambda item: (float(item["credits_per_estimated_damage"]), item["weapon"]),
        )[:10],
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def _format_efficiency(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.3f}"


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("Analyse des armes")
    lines.append("")
    lines.append(f"Matchs analyses: {report['match_count']}")
    lines.append(
        "Attention: 'arme la plus achetee' est ici approximee par l'arme la plus souvent equipee au debut du round."
    )
    lines.append(
        "Les degats par arme sont estimes via les damage_events du round attribues a l'arme equipee a ce moment-la."
    )
    lines.append("")

    sections = [
        ("Armes les plus equipees", report["most_equipped_weapons"]),
        ("Armes avec le plus de kills", report["highest_kill_weapons"]),
        ("Armes avec le plus de degats estimes", report["highest_estimated_damage_weapons"]),
        ("Armes les moins efficaces", report["least_efficient_weapons"]),
        ("Armes les plus efficaces", report["most_efficient_weapons"]),
    ]

    for title, rows in sections:
        lines.append(title)
        for row in rows:
            lines.append(
                f"- {row['weapon']}: rounds={row['rounds_equipped']} kills={row['kills']} "
                f"degats_estimes={row['estimated_damage']:.0f} "
                f"credits/degat={_format_efficiency(row['credits_per_estimated_damage'])} "
                f"degats/1000cr={_format_efficiency(row['estimated_damage_per_1000_credits'])}"
            )
        lines.append("")

    lines.append("Detail complet")
    for row in report["weapons"]:
        lines.append(
            f"- {row['weapon']}: prix={row['price']} rounds={row['rounds_equipped']} kills={row['kills']} "
            f"degats_estimes={row['estimated_damage']:.0f} damage/round={row['damage_per_round_equipped']:.2f} "
            f"kills/round={row['kills_per_round_equipped']:.3f} "
            f"credits/degat={_format_efficiency(row['credits_per_estimated_damage'])}"
        )

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.json_dir.is_dir():
        raise SystemExit(f"Dossier JSON introuvable: {args.json_dir}")

    report = build_report(args.json_dir, args.min_rounds, args.min_estimated_damage)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Armes analysees: {len(report['weapons'])}")


if __name__ == "__main__":
    main()
