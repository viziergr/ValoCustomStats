#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    import matplotlib.pyplot as plt
    import pandas as pd
    import seaborn as sns
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "pandas, seaborn et matplotlib sont requis. Installe-les avec: pip install pandas seaborn matplotlib"
    ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genere une heatmap des zones de tir (head/body/leg) par joueur."
    )
    parser.add_argument("--json-dir", type=Path, default=Path("json"))
    parser.add_argument("--output-png", type=Path, default=Path("plots/shot_zone_heatmap.png"))
    parser.add_argument("--output-json", type=Path, default=Path("shot_zone_heatmap_report.json"))
    parser.add_argument("--min-matches", type=int, default=10)
    parser.add_argument("--top-players", type=int, default=20)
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


def build_rows(json_dir: Path, min_matches: int) -> list[dict[str, Any]]:
    totals_by_player: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "match_count": 0.0,
            "headshots": 0.0,
            "bodyshots": 0.0,
            "legshots": 0.0,
        }
    )

    for json_file in sorted(json_dir.glob("*.json")):
        try:
            payload = load_json(json_file)
        except Exception:
            continue

        for match in extract_matches_from_export(payload):
            players = match.get("players", [])
            if not isinstance(players, list):
                continue

            for player in players:
                if not isinstance(player, dict):
                    continue
                riot_id = build_riot_id(player)
                stats = player.get("stats")
                if not isinstance(stats, dict):
                    stats = {}
                entry = totals_by_player[riot_id]
                entry["match_count"] += 1
                entry["headshots"] += float(stats.get("headshots", 0.0) or 0.0)
                entry["bodyshots"] += float(stats.get("bodyshots", 0.0) or 0.0)
                entry["legshots"] += float(stats.get("legshots", 0.0) or 0.0)

    rows: list[dict[str, Any]] = []
    for riot_id, totals in totals_by_player.items():
        match_count = int(totals["match_count"])
        if match_count < min_matches:
            continue
        total_shots = totals["headshots"] + totals["bodyshots"] + totals["legshots"]
        if total_shots <= 0:
            continue
        rows.append(
            {
                "riot_id": riot_id,
                "match_count": match_count,
                "head_rate": totals["headshots"] / total_shots,
                "body_rate": totals["bodyshots"] / total_shots,
                "leg_rate": totals["legshots"] / total_shots,
                "headshots": int(totals["headshots"]),
                "bodyshots": int(totals["bodyshots"]),
                "legshots": int(totals["legshots"]),
                "total_shots": int(total_shots),
            }
        )

    rows.sort(key=lambda item: (-item["match_count"], item["riot_id"]))
    return rows


def main() -> None:
    args = parse_args()
    if not args.json_dir.is_dir():
        raise SystemExit(f"Dossier JSON introuvable: {args.json_dir}")

    rows = build_rows(args.json_dir, args.min_matches)
    args.output_png.parent.mkdir(parents=True, exist_ok=True)

    report = {"min_matches": args.min_matches, "players": rows}
    args.output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if not rows:
        raise SystemExit("Aucun joueur eligible pour la heatmap.")

    selected = rows[: args.top_players]
    df = pd.DataFrame(
        [
            {"riot_id": row["riot_id"], "zone": "Head", "rate": row["head_rate"]}
            for row in selected
        ]
        + [
            {"riot_id": row["riot_id"], "zone": "Body", "rate": row["body_rate"]}
            for row in selected
        ]
        + [
            {"riot_id": row["riot_id"], "zone": "Leg", "rate": row["leg_rate"]}
            for row in selected
        ]
    )
    pivot = df.pivot(index="riot_id", columns="zone", values="rate")

    plt.figure(figsize=(8, max(6, len(selected) * 0.45)))
    sns.set_theme(style="whitegrid")
    ax = sns.heatmap(pivot, annot=True, fmt=".1%", cmap="YlOrRd", cbar_kws={"label": "Part des impacts"})
    ax.set_title("Heatmap des zones de tir par joueur")
    ax.set_xlabel("Zone touchee")
    ax.set_ylabel("Joueur")
    plt.tight_layout()
    plt.savefig(args.output_png, dpi=170)
    plt.close()

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Heatmap PNG ecrite dans: {args.output_png.resolve()}")
    print(f"Joueurs representes: {len(selected)}")


if __name__ == "__main__":
    main()
