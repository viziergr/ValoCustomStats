#!/usr/bin/env python3
"""
Decoupe un gros export JSON Valorant en dossiers par match et fichiers par round.

Usage:
    python3 split_valorant_matches.py input.json
    python3 split_valorant_matches.py input.json --output-dir output_matches
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Decoupe un export JSON Valorant en dossiers par match et fichiers par round."
    )
    parser.add_argument("input_file", type=Path, help="Chemin vers le fichier JSON source.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("matches_output"),
        help="Dossier de sortie. Par defaut: matches_output",
    )
    parser.add_argument(
        "--include-raw-round-json",
        action="store_true",
        help="Ajoute aussi un fichier raw.json complet pour chaque round.",
    )
    return parser.parse_args()


def sanitize_name(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    clean = clean.strip("._")
    return clean or "unknown"


def build_player_file_stem(player: dict[str, Any]) -> str:
    name = str(player.get("name") or "").strip()
    tag = str(player.get("tag") or "").strip()
    puuid = str(player.get("puuid") or "").strip()

    if name and tag:
        return sanitize_name(f"{name}#{tag}")

    if name:
        return sanitize_name(name)

    if puuid:
        return sanitize_name(puuid)

    return "unknown_player"


def load_json(file_path: Path) -> Any:
    with file_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def extract_matches(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        body = payload.get("body")
        if isinstance(body, dict):
            return extract_matches(body)

    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]

    if not isinstance(payload, dict):
        raise ValueError("Le fichier JSON doit contenir une liste ou un objet JSON.")

    for key in ("data", "matches", "results"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]

    if _looks_like_match(payload):
        return [payload]

    raise ValueError("Impossible de trouver une liste de matchs dans le JSON.")


def _looks_like_match(candidate: dict[str, Any]) -> bool:
    return any(
        key in candidate
        for key in ("match_id", "metadata", "rounds", "round_results", "players", "teams")
    )


def get_match_id(match: dict[str, Any], index: int) -> str:
    metadata = match.get("metadata")
    if isinstance(metadata, dict):
        for key in ("matchid", "match_id", "id"):
            value = metadata.get(key)
            if value:
                return str(value)

    for key in ("match_id", "matchid", "id"):
        value = match.get(key)
        if value:
            return str(value)

    return f"match_{index:04d}"


def get_rounds(match: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("rounds", "round_results", "roundResults"):
        value = match.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]

    metadata = match.get("metadata")
    if isinstance(metadata, dict):
        for key in ("rounds", "round_results"):
            value = metadata.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]

    return []


def summarize_match(match: dict[str, Any], round_count: int) -> dict[str, Any]:
    metadata = match.get("metadata") if isinstance(match.get("metadata"), dict) else {}
    players = match.get("players") if isinstance(match.get("players"), list) else []
    teams = match.get("teams") if isinstance(match.get("teams"), list) else match.get("teams", {})
    team_compositions: dict[str, list[dict[str, Any]]] = {}

    for player in players:
        if not isinstance(player, dict):
            continue

        team_id = str(player.get("team_id") or player.get("team") or "Unknown")
        agent = player.get("agent") if isinstance(player.get("agent"), dict) else {}
        entry = {
            "puuid": player.get("puuid"),
            "name": player.get("name"),
            "tag": player.get("tag"),
            "riot_id": _build_riot_id(player),
            "agent": agent.get("name"),
            "agent_id": agent.get("id"),
            "match_stats": _extract_match_stats(player),
        }
        team_compositions.setdefault(team_id, []).append(entry)

    return {
        "match_id": get_match_id(match, 0),
        "map": metadata.get("map") or match.get("map"),
        "mode": metadata.get("mode") or match.get("mode"),
        "game_start": (
            metadata.get("started_at")
            or metadata.get("game_start")
            or metadata.get("game_start_patched")
            or match.get("started_at")
            or match.get("game_start")
        ),
        "match_date": _extract_match_date(
            metadata.get("started_at")
            or metadata.get("game_start")
            or metadata.get("game_start_patched")
            or match.get("started_at")
            or match.get("game_start")
        ),
        "round_count": round_count,
        "player_count": len(players),
        "teams": teams,
        "team_compositions": team_compositions,
    }


def _build_riot_id(player: dict[str, Any]) -> str | None:
    name = str(player.get("name") or "").strip()
    tag = str(player.get("tag") or "").strip()

    if name and tag:
        return f"{name}#{tag}"
    if name:
        return name
    return None


def _extract_match_stats(player: dict[str, Any]) -> dict[str, Any]:
    stats = player.get("stats")
    if not isinstance(stats, dict):
        return {}

    return {
        "score": stats.get("score"),
        "kills": stats.get("kills"),
        "deaths": stats.get("deaths"),
        "assists": stats.get("assists"),
        "headshots": stats.get("headshots"),
        "bodyshots": stats.get("bodyshots"),
        "legshots": stats.get("legshots"),
    }


def _extract_match_date(value: Any) -> str | None:
    if not isinstance(value, str):
        return None

    return value[:10] if len(value) >= 10 else value


def summarize_round(round_data: dict[str, Any], round_index: int) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "round_index": round_index,
        "round_number": _first_non_empty(
            round_data.get("round_number"),
            round_data.get("roundNumber"),
            round_index,
        ),
        "winning_team": _first_non_empty(
            round_data.get("winning_team"),
            round_data.get("winningTeam"),
            round_data.get("winner"),
        ),
        "bomb_planted": _first_non_empty(
            round_data.get("bomb_planted"),
            round_data.get("bombPlanted"),
        ),
        "bomb_defused": _first_non_empty(
            round_data.get("bomb_defused"),
            round_data.get("bombDefused"),
        ),
        "plant_site": _first_non_empty(
            round_data.get("plant_site"),
            round_data.get("plantSite"),
        ),
        "end_type": _first_non_empty(
            round_data.get("end_type"),
            round_data.get("endType"),
        ),
        "duration_ms": _first_non_empty(
            round_data.get("round_duration_ms"),
            round_data.get("duration_ms"),
            round_data.get("duration"),
        ),
    }

    for key, value in round_data.items():
        if key in summary:
            continue

        if isinstance(value, (str, int, float, bool)) or value is None:
            summary[key] = value
            continue

        if isinstance(value, list):
            summary[key] = value
            continue

        if isinstance(value, dict):
            summary[key] = value

    return summary


def _first_non_empty(*values: Any) -> Any:
    for value in values:
        if value is not None and value != "":
            return value
    return None


def write_json(file_path: Path, payload: Any) -> None:
    with file_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def extract_round_player_files(round_data: dict[str, Any], round_index: int) -> list[tuple[str, dict[str, Any]]]:
    player_files: list[tuple[str, dict[str, Any]]] = []
    player_stats = round_data.get("stats")

    if not isinstance(player_stats, list):
        return player_files

    for player_entry in player_stats:
        if not isinstance(player_entry, dict):
            continue

        player = player_entry.get("player")
        if not isinstance(player, dict):
            continue

        puuid = str(player.get("puuid") or "")
        if not puuid:
            continue

        payload: dict[str, Any] = {
            "round_index": round_index,
            "round_id": round_data.get("id"),
            "round_result": round_data.get("result"),
            "winning_team": round_data.get("winning_team"),
            "player": player,
            "stats": player_entry.get("stats"),
            "ability_casts": player_entry.get("ability_casts"),
            "damage_events": player_entry.get("damage_events"),
            "economy": player_entry.get("economy"),
            "was_afk": player_entry.get("was_afk"),
            "received_penalty": player_entry.get("received_penalty"),
            "stayed_in_spawn": player_entry.get("stayed_in_spawn"),
        }

        plant = round_data.get("plant")
        if isinstance(plant, dict):
            payload["plant_event"] = _extract_player_round_event(plant, puuid)

        defuse = round_data.get("defuse")
        if isinstance(defuse, dict):
            payload["defuse_event"] = _extract_player_round_event(defuse, puuid)

        player_files.append((build_player_file_stem(player), payload))

    return player_files


def _extract_player_round_event(event_data: dict[str, Any], puuid: str) -> dict[str, Any] | None:
    player = event_data.get("player")
    if not isinstance(player, dict) or str(player.get("puuid") or "") != puuid:
        return None

    filtered_event: dict[str, Any] = {}
    for key, value in event_data.items():
        if key == "player_locations" and isinstance(value, list):
            filtered_event[key] = [
                item for item in value
                if isinstance(item, dict)
                and isinstance(item.get("player"), dict)
                and str(item["player"].get("puuid") or "") == puuid
            ]
        else:
            filtered_event[key] = value

    return filtered_event


def process_matches(matches: list[dict[str, Any]], output_dir: Path, include_raw_round_json: bool) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, Any]] = []

    for match_index, match in enumerate(matches, start=1):
        match_id = sanitize_name(get_match_id(match, match_index))
        match_dir = output_dir / match_id
        rounds_dir = match_dir / "rounds"
        rounds_dir.mkdir(parents=True, exist_ok=True)

        rounds = get_rounds(match)
        summary = summarize_match(match, len(rounds))
        summary["match_id"] = match_id
        write_json(match_dir / "match_summary.json", summary)

        for round_index, round_data in enumerate(rounds, start=1):
            round_summary = summarize_round(round_data, round_index)
            write_json(rounds_dir / f"round_{round_index:02d}.json", round_summary)

            round_detail_dir = rounds_dir / f"round_{round_index:02d}"
            players_dir = round_detail_dir / "players"
            players_dir.mkdir(parents=True, exist_ok=True)

            for player_file_name, player_payload in extract_round_player_files(round_data, round_index):
                write_json(players_dir / f"{player_file_name}.json", player_payload)

            if include_raw_round_json:
                round_detail_dir.mkdir(parents=True, exist_ok=True)
                write_json(round_detail_dir / "raw.json", round_data)

        manifest.append(
            {
                "match_id": match_id,
                "round_count": len(rounds),
                "output_dir": str(match_dir),
            }
        )

    write_json(output_dir / "manifest.json", manifest)


def main() -> None:
    args = parse_args()

    if not args.input_file.is_file():
        raise SystemExit(f"Fichier introuvable: {args.input_file}")

    payload = load_json(args.input_file)
    matches = extract_matches(payload)

    if not matches:
        raise SystemExit("Aucun match trouve dans le fichier JSON.")

    process_matches(matches, args.output_dir, args.include_raw_round_json)

    print(f"{len(matches)} match(s) traite(s).")
    print(f"Sortie ecrite dans: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
