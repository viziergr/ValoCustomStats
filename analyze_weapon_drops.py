#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


WEAPON_COST = {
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
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Infere des dons/receptions probables d'armes a partir des economies de round."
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
        default=Path("weapon_drop_report.json"),
        help="Fichier JSON de sortie",
    )
    parser.add_argument(
        "--output-txt",
        type=Path,
        default=Path("weapon_drop_report.txt"),
        help="Fichier texte de sortie",
    )
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=0.6,
        help="Seuil de confiance minimal pour conserver un drop probable. Par defaut: 0.6",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def weapon_cost(name: str | None) -> int:
    if not name:
        return 0
    return WEAPON_COST.get(name, 0)


def build_riot_id(player: dict[str, Any]) -> str:
    name = str(player.get("name") or "").strip()
    tag = str(player.get("tag") or "").strip()
    return f"{name}#{tag}" if name and tag else name or "Unknown"


def analyze_round(raw_round: dict[str, Any], match_id: str, round_index: int, min_confidence: float) -> list[dict[str, Any]]:
    stats = raw_round.get("stats", [])
    if not isinstance(stats, list):
        return []

    by_team: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in stats:
        if not isinstance(row, dict):
            continue
        player = row.get("player")
        economy = row.get("economy")
        round_stats = row.get("stats")
        if not isinstance(player, dict) or not isinstance(economy, dict) or not isinstance(round_stats, dict):
            continue

        team = str(player.get("team") or "")
        weapon = economy.get("weapon") if isinstance(economy.get("weapon"), dict) else {}
        armor = economy.get("armor") if isinstance(economy.get("armor"), dict) else None
        weapon_name = str(weapon.get("name") or "")
        loadout_value = int(economy.get("loadout_value", 0) or 0)
        remaining = int(economy.get("remaining", 0) or 0)

        by_team[team].append(
            {
                "riot_id": build_riot_id(player),
                "team": team,
                "weapon_name": weapon_name,
                "weapon_cost": weapon_cost(weapon_name),
                "loadout_value": loadout_value,
                "remaining": remaining,
                "has_armor": armor is not None,
                "score": int(round_stats.get("score", 0) or 0),
                "kills": int(round_stats.get("kills", 0) or 0),
            }
        )

    events: list[dict[str, Any]] = []
    for team, players in by_team.items():
        probable_receivers = [
            p for p in players
            if p["weapon_cost"] >= 2400 and p["remaining"] >= 1400
        ]
        probable_givers = [
            p for p in players
            if p["weapon_cost"] <= 800 and p["loadout_value"] <= 1600 and p["remaining"] <= 400
        ]

        for receiver in probable_receivers:
            for giver in probable_givers:
                if receiver["riot_id"] == giver["riot_id"]:
                    continue

                confidence = score_drop_confidence(giver, receiver)
                if confidence < min_confidence:
                    continue

                events.append(
                    {
                        "match_id": match_id,
                        "round_index": round_index,
                        "team": team,
                        "giver": giver["riot_id"],
                        "receiver": receiver["riot_id"],
                        "receiver_weapon": receiver["weapon_name"],
                        "receiver_remaining": receiver["remaining"],
                        "giver_weapon": giver["weapon_name"],
                        "giver_remaining": giver["remaining"],
                        "receiver_score": receiver["score"],
                        "receiver_kills": receiver["kills"],
                        "giver_score": giver["score"],
                        "giver_kills": giver["kills"],
                        "confidence": confidence,
                    }
                )

    return events


def score_drop_confidence(giver: dict[str, Any], receiver: dict[str, Any]) -> float:
    score = 0.0

    if receiver["weapon_cost"] >= 2900:
        score += 0.30
    elif receiver["weapon_cost"] >= 2400:
        score += 0.20

    if receiver["remaining"] >= 2000:
        score += 0.25
    elif receiver["remaining"] >= 1400:
        score += 0.15

    if giver["weapon_cost"] <= 500:
        score += 0.20
    elif giver["weapon_cost"] <= 800:
        score += 0.12

    if giver["remaining"] <= 100:
        score += 0.15
    elif giver["remaining"] <= 400:
        score += 0.10

    if giver["loadout_value"] <= 1200:
        score += 0.10

    return min(score, 1.0)


def build_report(matches_dir: Path, min_confidence: float) -> dict[str, Any]:
    events: list[dict[str, Any]] = []

    for match_dir in sorted(matches_dir.iterdir()):
        if not match_dir.is_dir():
            continue
        match_id = match_dir.name
        for raw_path in sorted((match_dir / "rounds").glob("round_*/raw.json")):
            round_name = raw_path.parent.name
            try:
                round_index = int(round_name.split("_")[1])
            except Exception:
                round_index = 0
            raw_round = load_json(raw_path)
            events.extend(analyze_round(raw_round, match_id, round_index, min_confidence))

    received_counter: Counter[str] = Counter()
    given_counter: Counter[str] = Counter()
    weapon_received_counter: dict[str, Counter[str]] = defaultdict(Counter)
    weapon_given_counter: dict[str, Counter[str]] = defaultdict(Counter)
    receiver_score_total: Counter[str] = Counter()
    receiver_kills_total: Counter[str] = Counter()

    for event in events:
        receiver = event["receiver"]
        giver = event["giver"]
        weapon = event["receiver_weapon"]
        received_counter[receiver] += 1
        given_counter[giver] += 1
        weapon_received_counter[receiver][weapon] += 1
        weapon_given_counter[giver][weapon] += 1
        receiver_score_total[receiver] += int(event["receiver_score"])
        receiver_kills_total[receiver] += int(event["receiver_kills"])

    players = []
    all_players = sorted(set(received_counter.keys()) | set(given_counter.keys()))
    for riot_id in all_players:
        received = int(received_counter[riot_id])
        given = int(given_counter[riot_id])
        players.append(
            {
                "riot_id": riot_id,
                "probable_received_count": received,
                "probable_given_count": given,
                "top_received_weapons": weapon_received_counter[riot_id].most_common(),
                "top_given_weapons": weapon_given_counter[riot_id].most_common(),
                "avg_score_when_receiving": (receiver_score_total[riot_id] / received) if received > 0 else 0.0,
                "avg_kills_when_receiving": (receiver_kills_total[riot_id] / received) if received > 0 else 0.0,
            }
        )
    players.sort(key=lambda item: (-item["probable_received_count"], -item["probable_given_count"], item["riot_id"]))

    return {
        "min_confidence": min_confidence,
        "event_count": len(events),
        "events": events,
        "players": players,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("Dons / receptions probables d'armes")
    lines.append(f"Seuil de confiance: {report['min_confidence']}")
    lines.append(f"Evenements probables: {report['event_count']}")
    lines.append("")
    lines.append("Joueurs")
    lines.append("")

    for player in report["players"][:50]:
        lines.append(
            f"{player['riot_id']} | recoit_probable={player['probable_received_count']} | "
            f"donne_probable={player['probable_given_count']} | "
            f"score_moyen_quand_recoit={player['avg_score_when_receiving']:.1f} | "
            f"kills_moyennes_quand_recoit={player['avg_kills_when_receiving']:.2f}"
        )
        if player["top_received_weapons"]:
            lines.append(
                "  armes recues probables: " +
                ", ".join(f"{weapon} x{count}" for weapon, count in player["top_received_weapons"][:5])
            )
        if player["top_given_weapons"]:
            lines.append(
                "  armes donnees probables: " +
                ", ".join(f"{weapon} x{count}" for weapon, count in player["top_given_weapons"][:5])
            )
        lines.append("")

    lines.append("Exemples d'evenements")
    lines.append("")
    for event in report["events"][:100]:
        lines.append(
            f"match={event['match_id']} round={event['round_index']} team={event['team']} | "
            f"{event['giver']} -> {event['receiver']} | "
            f"arme={event['receiver_weapon']} | confiance={event['confidence']:.2f}"
        )

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.matches_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.matches_dir}")

    report = build_report(args.matches_dir, args.min_confidence)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Evenements probables: {report['event_count']}")
    print(f"Joueurs impliques: {len(report['players'])}")


if __name__ == "__main__":
    main()
