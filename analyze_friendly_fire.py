#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse le friendly fire depuis les exports JSON Valorant."
    )
    parser.add_argument("--json-dir", type=Path, default=Path("json"))
    parser.add_argument("--output-json", type=Path, default=Path("friendly_fire_report.json"))
    parser.add_argument("--output-txt", type=Path, default=Path("friendly_fire_report.txt"))
    parser.add_argument("--min-matches", type=int, default=1)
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


def build_riot_id(player: dict[str, Any]) -> str:
    name = str(player.get("name") or "").strip()
    tag = str(player.get("tag") or "").strip()
    return f"{name}#{tag}" if name and tag else name or "Unknown"


def build_report(json_dir: Path, min_matches: int) -> dict[str, Any]:
    stats_by_player: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "match_count": 0.0,
            "incoming_total": 0.0,
            "outgoing_total": 0.0,
            "afk_rounds_total": 0.0,
            "spawn_rounds_total": 0.0,
        }
    )
    total_matches = 0

    for json_file in sorted(json_dir.glob("*.json")):
        try:
            payload = load_json(json_file)
        except Exception:
            continue

        for match in extract_matches_from_export(payload):
            total_matches += 1
            players = match.get("players", [])
            if not isinstance(players, list):
                continue

            for player in players:
                if not isinstance(player, dict):
                    continue
                riot_id = build_riot_id(player)
                behavior = player.get("behavior")
                if not isinstance(behavior, dict):
                    behavior = {}
                friendly_fire = behavior.get("friendly_fire")
                if not isinstance(friendly_fire, dict):
                    friendly_fire = {}

                entry = stats_by_player[riot_id]
                entry["match_count"] += 1
                entry["incoming_total"] += float(friendly_fire.get("incoming", 0.0) or 0.0)
                entry["outgoing_total"] += float(friendly_fire.get("outgoing", 0.0) or 0.0)
                entry["afk_rounds_total"] += float(behavior.get("afk_rounds", 0.0) or 0.0)
                entry["spawn_rounds_total"] += float(behavior.get("rounds_in_spawn", 0.0) or 0.0)

    players = []
    for riot_id, stats in stats_by_player.items():
        match_count = int(stats["match_count"])
        if match_count < min_matches:
            continue
        incoming_total = float(stats["incoming_total"])
        outgoing_total = float(stats["outgoing_total"])
        players.append(
            {
                "riot_id": riot_id,
                "match_count": match_count,
                "friendly_fire_incoming_total": incoming_total,
                "friendly_fire_outgoing_total": outgoing_total,
                "friendly_fire_incoming_per_match": incoming_total / match_count if match_count else 0.0,
                "friendly_fire_outgoing_per_match": outgoing_total / match_count if match_count else 0.0,
                "net_friendly_fire": outgoing_total - incoming_total,
                "afk_rounds_total": float(stats["afk_rounds_total"]),
                "spawn_rounds_total": float(stats["spawn_rounds_total"]),
            }
        )

    players.sort(key=lambda item: (-item["friendly_fire_outgoing_total"], item["riot_id"]))
    return {
        "match_count": total_matches,
        "min_matches": min_matches,
        "players": players,
        "top_outgoing": sorted(players, key=lambda item: (-item["friendly_fire_outgoing_total"], item["riot_id"]))[:15],
        "top_incoming": sorted(players, key=lambda item: (-item["friendly_fire_incoming_total"], item["riot_id"]))[:15],
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("Friendly fire")
    lines.append(f"Matchs analyses: {report['match_count']}")
    lines.append(f"Filtre min_matches: {report['min_matches']}")
    lines.append("")

    lines.append("Top outgoing")
    for row in report["top_outgoing"]:
        lines.append(
            f"- {row['riot_id']}: outgoing={row['friendly_fire_outgoing_total']:.1f} "
            f"incoming={row['friendly_fire_incoming_total']:.1f} "
            f"outgoing/match={row['friendly_fire_outgoing_per_match']:.2f}"
        )
    lines.append("")

    lines.append("Top incoming")
    for row in report["top_incoming"]:
        lines.append(
            f"- {row['riot_id']}: incoming={row['friendly_fire_incoming_total']:.1f} "
            f"outgoing={row['friendly_fire_outgoing_total']:.1f} "
            f"incoming/match={row['friendly_fire_incoming_per_match']:.2f}"
        )
    lines.append("")

    lines.append("Detail complet")
    for row in report["players"]:
        lines.append(
            f"- {row['riot_id']}: matchs={row['match_count']} outgoing={row['friendly_fire_outgoing_total']:.1f} "
            f"incoming={row['friendly_fire_incoming_total']:.1f} net={row['net_friendly_fire']:.1f} "
            f"afk_rounds={row['afk_rounds_total']:.1f} spawn_rounds={row['spawn_rounds_total']:.1f}"
        )

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.json_dir.is_dir():
        raise SystemExit(f"Dossier JSON introuvable: {args.json_dir}")

    report = build_report(args.json_dir, args.min_matches)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs analyses: {len(report['players'])}")


if __name__ == "__main__":
    main()
