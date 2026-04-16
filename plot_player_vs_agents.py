#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    import matplotlib.pyplot as plt
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "matplotlib n'est pas installe. Installe-le avec: pip install matplotlib"
    ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genere un graphe des performances d'un joueur contre les agents."
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=Path("agent_impact_report.json"),
        help="Rapport JSON produit par analyze_agent_impact.py",
    )
    parser.add_argument(
        "--player",
        required=True,
        help='Riot ID du joueur, par ex. "Lagia#0102"',
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="PNG de sortie. Par defaut: plots/<player>_vs_agents.png",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=12,
        help="Nombre max d'agents a afficher. Par defaut: 12",
    )
    parser.add_argument(
        "--sort-by",
        choices=["damage", "ka", "share"],
        default="damage",
        help="Tri des agents: damage, ka, share. Par defaut: damage",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def sanitize_name(value: str) -> str:
    return "".join(char if char.isalnum() or char in ("-", "_") else "_" for char in value).strip("_") or "player"


def get_player_payload(report: dict[str, Any], riot_id: str) -> dict[str, Any]:
    for player in report.get("players", []):
        if isinstance(player, dict) and str(player.get("riot_id") or "") == riot_id:
            return player
    raise ValueError(f"Joueur introuvable dans le rapport: {riot_id}")


def sort_rows(rows: list[dict[str, Any]], sort_by: str) -> list[dict[str, Any]]:
    key_name = {
        "damage": "damage_per_round",
        "ka": "kill_or_assist_per_round",
        "share": "team_damage_share",
    }[sort_by]
    return sorted(rows, key=lambda row: float(row.get(key_name, 0.0) or 0.0), reverse=True)


def plot_player_vs_agents(player: dict[str, Any], output_path: Path, top: int, sort_by: str) -> None:
    rows = [row for row in player.get("agent_impact", []) if isinstance(row, dict)]
    if not rows:
        raise ValueError("Ce joueur n'a aucune donnee agent_impact exploitable.")

    rows = sort_rows(rows, sort_by)[:top]
    agents = [str(row.get("agent") or "Unknown") for row in rows]
    damage_per_round = [float(row.get("damage_per_round", 0.0) or 0.0) for row in rows]
    ka_per_round = [float(row.get("kill_or_assist_per_round", 0.0) or 0.0) for row in rows]
    team_share = [float(row.get("team_damage_share", 0.0) or 0.0) * 100 for row in rows]
    rounds_against = [int(row.get("rounds_against", 0) or 0) for row in rows]

    fig, ax1 = plt.subplots(figsize=(14, 8))
    x = list(range(len(agents)))

    bars = ax1.bar(x, damage_per_round, color="#2e86ab", alpha=0.8, label="Damage / round")
    ax1.set_ylabel("Damage par round", color="#2e86ab")
    ax1.tick_params(axis="y", labelcolor="#2e86ab")
    ax1.set_xticks(x)
    ax1.set_xticklabels(agents, rotation=35, ha="right")
    ax1.set_title(f"{player['riot_id']} vs agents")
    ax1.grid(True, axis="y", alpha=0.18)

    ax2 = ax1.twinx()
    ax2.plot(x, ka_per_round, color="#d1495b", marker="o", linewidth=2.0, label="K+A / round")
    ax2.plot(x, team_share, color="#3c8d40", marker="s", linewidth=1.8, label="Part degats equipe (%)")
    ax2.set_ylabel("K+A / round / Part degats equipe (%)")

    for idx, (bar, rounds) in enumerate(zip(bars, rounds_against)):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.35,
            f"{rounds}r",
            ha="center",
            va="bottom",
            fontsize=8,
            color="#555555",
        )

    handles1, labels1 = ax1.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(handles1 + handles2, labels1 + labels2, loc="upper right")

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=170)
    plt.close(fig)


def main() -> None:
    args = parse_args()
    if not args.report_json.is_file():
        raise SystemExit(f"Rapport introuvable: {args.report_json}")

    report = load_json(args.report_json)
    player = get_player_payload(report, args.player)

    output_path = args.output
    if output_path is None:
        output_path = Path("plots") / f"{sanitize_name(args.player)}_vs_agents.png"

    plot_player_vs_agents(player, output_path, args.top, args.sort_by)
    print(f"Graphe ecrit dans: {output_path.resolve()}")


if __name__ == "__main__":
    main()
