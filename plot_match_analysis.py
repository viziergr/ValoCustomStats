#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

try:
    import matplotlib.pyplot as plt
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "matplotlib n'est pas installe. Installe-le avec: pip install matplotlib"
    ) from exc


CLUSTER_COLORS = [
    "#d1495b",
    "#2e86ab",
    "#3c8d40",
    "#f4a259",
    "#7b6cf6",
    "#6b705c",
    "#d17a22",
    "#4f5d75",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genere des graphes PNG a partir de l'analyse ML Valorant."
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=Path("analysis_report.json"),
        help="Rapport JSON produit par ml_match_analysis.py",
    )
    parser.add_argument(
        "--matches-dir",
        type=Path,
        default=Path("matches_output"),
        help="Dossier matches_output pour le graphe de coequipiers",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("plots"),
        help="Dossier de sortie des PNG",
    )
    parser.add_argument(
        "--network-min-shared-matches",
        type=int,
        default=3,
        help="Nombre minimal de matchs joues ensemble pour garder une liaison dans le reseau",
    )
    return parser.parse_args()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def cluster_color(cluster_id: int | None) -> str:
    if cluster_id is None:
        return "#999999"
    return CLUSTER_COLORS[cluster_id % len(CLUSTER_COLORS)]


def plot_player_scatter(report: dict[str, Any], output_path: Path) -> None:
    players = report.get("players", [])
    if not isinstance(players, list) or not players:
        raise ValueError("Aucun joueur disponible dans le rapport.")

    fig, ax = plt.subplots(figsize=(14, 10))

    plotted_labels: set[str] = set()

    for player in players:
        if not isinstance(player, dict):
            continue

        cluster_id = player.get("cluster_id")
        if not isinstance(cluster_id, int):
            continue

        x = float(player.get("avg_kills", 0.0) or 0.0)
        y = float(player.get("avg_deaths", 0.0) or 0.0)
        size = max(float(player.get("match_count", 1) or 1), 1.0) * 14
        color = cluster_color(cluster_id)

        label = None
        cluster_label = build_cluster_label(report, cluster_id)
        if cluster_label not in plotted_labels:
            label = cluster_label
            plotted_labels.add(cluster_label)

        ax.scatter(
            x,
            y,
            s=size,
            c=color,
            alpha=0.78,
            edgecolors="white",
            linewidths=0.7,
            label=label,
        )

        if int(player.get("match_count", 0) or 0) >= 15:
            ax.text(
                x + 0.08,
                y + 0.08,
                str(player.get("riot_id") or ""),
                fontsize=8,
                alpha=0.82,
            )

    ax.set_title("Profils de joueurs: kills moyens vs deaths moyennes", fontsize=16)
    ax.set_xlabel("Kills moyens par match")
    ax.set_ylabel("Deaths moyennes par match")
    ax.grid(True, alpha=0.2)
    ax.legend(title="Clusters", loc="best", fontsize=9)
    fig.tight_layout()
    fig.savefig(output_path, dpi=170)
    plt.close(fig)


def build_cluster_label(report: dict[str, Any], cluster_id: Any) -> str:
    if cluster_id is None:
        return "Non clusterise"

    for cluster in report.get("clusters", []):
        if isinstance(cluster, dict) and cluster.get("cluster_id") == cluster_id:
            return str(cluster.get("label") or f"Cluster {cluster_id}")
    return f"Cluster {cluster_id}"


def plot_teammate_network(matches_dir: Path, report: dict[str, Any], output_path: Path, min_shared_matches: int) -> None:
    graph = build_teammate_graph(matches_dir)
    if not graph["nodes"]:
        raise ValueError("Impossible de construire le graphe de coequipiers.")

    positions = compute_circle_positions(list(graph["nodes"]))
    fig, ax = plt.subplots(figsize=(14, 14))
    ax.set_title("Reseau des joueurs qui ont joue ensemble", fontsize=16)
    ax.axis("off")

    max_weight = max(graph["edges"].values()) if graph["edges"] else 1

    for (left, right), weight in graph["edges"].items():
        if weight < min_shared_matches:
            continue
        x1, y1 = positions[left]
        x2, y2 = positions[right]
        linewidth = 0.6 + (weight / max_weight) * 5.5
        ax.plot([x1, x2], [y1, y2], color="#6c757d", alpha=0.25, linewidth=linewidth)

    profile_by_riot = {
        str(player.get("riot_id")): player
        for player in report.get("players", [])
        if isinstance(player, dict)
    }

    for riot_id in graph["nodes"]:
        x, y = positions[riot_id]
        profile = profile_by_riot.get(riot_id, {})
        match_count = int(profile.get("match_count", 1) or 1)
        cluster_id = profile.get("cluster_id")
        color = cluster_color(cluster_id if isinstance(cluster_id, int) else None)
        size = 120 + match_count * 10

        ax.scatter([x], [y], s=size, c=color, alpha=0.92, edgecolors="white", linewidths=1.0)
        ax.text(x, y + 0.035, riot_id, ha="center", va="bottom", fontsize=8)

    legend_entries = build_network_legend(report)
    if legend_entries:
        handles = [
            plt.Line2D([0], [0], marker="o", color="w", label=label, markerfacecolor=color, markersize=10)
            for label, color in legend_entries
        ]
        ax.legend(handles=handles, title="Clusters", loc="upper right", fontsize=9)

    fig.tight_layout()
    fig.savefig(output_path, dpi=170)
    plt.close(fig)


def build_teammate_graph(matches_dir: Path) -> dict[str, Any]:
    nodes: set[str] = set()
    edges: Counter[tuple[str, str]] = Counter()

    for summary_file in matches_dir.glob("*/match_summary.json"):
        summary = load_json(summary_file)
        team_compositions = summary.get("team_compositions", {})
        if not isinstance(team_compositions, dict):
            continue

        for players in team_compositions.values():
            if not isinstance(players, list):
                continue
            riot_ids = sorted(
                str(player.get("riot_id") or "")
                for player in players
                if isinstance(player, dict) and player.get("riot_id")
            )
            riot_ids = [riot_id for riot_id in riot_ids if riot_id]
            nodes.update(riot_ids)

            for idx, left in enumerate(riot_ids):
                for right in riot_ids[idx + 1:]:
                    edges[(left, right)] += 1

    return {"nodes": nodes, "edges": edges}


def compute_circle_positions(nodes: list[str]) -> dict[str, tuple[float, float]]:
    if not nodes:
        return {}

    nodes = sorted(nodes)
    total = len(nodes)
    positions: dict[str, tuple[float, float]] = {}

    for idx, node in enumerate(nodes):
        angle = 2 * math.pi * idx / total
        radius = 1.0 + 0.18 * math.sin(idx * 0.7)
        positions[node] = (radius * math.cos(angle), radius * math.sin(angle))

    return positions


def build_network_legend(report: dict[str, Any]) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for cluster in report.get("clusters", []):
        if not isinstance(cluster, dict):
            continue
        cluster_id = cluster.get("cluster_id")
        if not isinstance(cluster_id, int):
            continue
        entries.append((str(cluster.get("label") or f"Cluster {cluster_id}"), cluster_color(cluster_id)))
    entries.append(("Non clusterise", "#999999"))
    return entries


def main() -> None:
    args = parse_args()

    if not args.report_json.is_file():
        raise SystemExit(f"Rapport introuvable: {args.report_json}")
    if not args.matches_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.matches_dir}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = load_json(args.report_json)

    scatter_path = args.output_dir / "players_scatter.png"
    network_path = args.output_dir / "teammates_network.png"

    plot_player_scatter(report, scatter_path)
    plot_teammate_network(args.matches_dir, report, network_path, args.network_min_shared_matches)

    print(f"Scatter plot ecrit dans: {scatter_path.resolve()}")
    print(f"Graphe reseau ecrit dans: {network_path.resolve()}")


if __name__ == "__main__":
    main()
