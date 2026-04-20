#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    import matplotlib.pyplot as plt
    import pandas as pd
    import seaborn as sns
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "pandas, seaborn et matplotlib sont requis. Installe-les avec: pip install -r requirements-analytics.txt"
    ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genere une heatmap joueur+agent joue vs agent ennemi."
    )
    parser.add_argument("--report-json", type=Path, default=Path("player_agent_matchups_report.json"))
    parser.add_argument("--output", type=Path, default=Path("plots/player_agent_matchups_heatmap.png"))
    parser.add_argument("--metric", choices=["damage_per_round", "kill_or_assist_per_round", "team_damage_share"], default="damage_per_round")
    parser.add_argument("--top-profiles", type=int, default=20)
    parser.add_argument("--top-enemy-agents", type=int, default=15)
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def build_dataframe(report: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for profile in report.get("profiles", []):
        if not isinstance(profile, dict):
            continue
        label = f"{profile.get('riot_id')} | {profile.get('played_agent')}"
        for row in profile.get("vs_enemy_agents", []):
            if not isinstance(row, dict):
                continue
            rows.append({
                "profile": label,
                "riot_id": profile.get("riot_id"),
                "played_agent": profile.get("played_agent"),
                "match_count": profile.get("match_count"),
                "enemy_agent": row.get("enemy_agent"),
                "rounds_against": row.get("rounds_against"),
                "damage_per_round": row.get("damage_per_round"),
                "kill_or_assist_per_round": row.get("kill_or_assist_per_round"),
                "team_damage_share": row.get("team_damage_share"),
            })
    return pd.DataFrame(rows)


def main() -> None:
    args = parse_args()
    if not args.report_json.is_file():
        raise SystemExit(f"Rapport introuvable: {args.report_json}")

    report = load_json(args.report_json)
    df = build_dataframe(report)
    if df.empty:
        raise SystemExit("Aucune donnée exploitable dans le rapport.")

    profile_order = (
        df.groupby("profile")["match_count"]
        .max()
        .sort_values(ascending=False)
        .head(args.top_profiles)
        .index
    )
    enemy_agent_order = (
        df.groupby("enemy_agent")["rounds_against"]
        .sum()
        .sort_values(ascending=False)
        .head(args.top_enemy_agents)
        .index
    )

    filtered = df[df["profile"].isin(profile_order) & df["enemy_agent"].isin(enemy_agent_order)]
    pivot = filtered.pivot_table(index="profile", columns="enemy_agent", values=args.metric, aggfunc="mean")

    sns.set_theme(style="whitegrid", context="talk")
    plt.figure(figsize=(18, max(8, len(profile_order) * 0.45)))
    cmap = "YlOrRd" if args.metric != "team_damage_share" else "Blues"
    sns.heatmap(pivot, cmap=cmap)
    plt.title(f"Heatmap joueur+agent joué vs agent ennemi ({args.metric})")
    plt.tight_layout()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(args.output, dpi=170)
    plt.close()
    print(f"Heatmap ecrite dans: {args.output.resolve()}")


if __name__ == "__main__":
    main()
