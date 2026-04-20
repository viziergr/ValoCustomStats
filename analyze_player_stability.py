#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse la stabilite des joueurs a partir de matches_output."
    )
    parser.add_argument("--matches-dir", type=Path, default=Path("matches_output"))
    parser.add_argument("--output-json", type=Path, default=Path("player_stability_report.json"))
    parser.add_argument("--output-txt", type=Path, default=Path("player_stability_report.txt"))
    parser.add_argument("--min-matches", type=int, default=10)
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def stddev(values: list[float]) -> float:
    if not values:
        return 0.0
    avg = mean(values)
    variance = sum((value - avg) ** 2 for value in values) / len(values)
    return math.sqrt(variance)


def percentile(sorted_values: list[float], ratio: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    index = ratio * (len(sorted_values) - 1)
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return sorted_values[lower]
    weight = index - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def confidence_interval_95(values: list[float]) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    avg = mean(values)
    if len(values) == 1:
        return (avg, avg)
    sd = stddev(values)
    margin = 1.96 * sd / math.sqrt(len(values))
    return (avg - margin, avg + margin)


def label_stability(score_cv: float, recent_delta_pct: float, zero_round_rate_avg: float) -> tuple[str, str]:
    if score_cv <= 0.18 and abs(recent_delta_pct) <= 0.05:
        return (
            "Tres stable",
            "Le score varie peu d'un match a l'autre et la forme recente reste proche de la moyenne.",
        )
    if score_cv >= 0.38:
        return (
            "Tres explosif",
            "Le joueur alterne plus fortement entre gros matchs et matchs faibles.",
        )
    if recent_delta_pct >= 0.12:
        return (
            "En progression",
            "La moyenne recente est nettement au-dessus de la moyenne historique.",
        )
    if recent_delta_pct <= -0.12:
        return (
            "En baisse",
            "La moyenne recente est nettement en dessous de la moyenne historique.",
        )
    if zero_round_rate_avg >= 0.40:
        return (
            "Impact irregulier",
            "Beaucoup de rounds a zero viennent rendre la production plus fragile.",
        )
    return (
        "Plutot stable",
        "Profil intermediaire avec une variance presente mais pas extreme.",
    )


def build_report(matches_dir: Path, min_matches: int) -> dict[str, Any]:
    per_player: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for summary_file in sorted(matches_dir.glob("*/match_summary.json")):
        summary = load_json(summary_file)
        match_id = str(summary.get("match_id") or summary_file.parent.name)
        match_date = str(summary.get("match_date") or "")
        for team_players in (summary.get("team_compositions") or {}).values():
            if not isinstance(team_players, list):
                continue
            for player in team_players:
                if not isinstance(player, dict):
                    continue
                riot_id = str(player.get("riot_id") or "")
                stats = player.get("match_stats")
                if not riot_id or not isinstance(stats, dict):
                    continue
                per_player[riot_id].append(
                    {
                        "match_id": match_id,
                        "match_date": match_date,
                        "agent": str(player.get("agent") or "Unknown"),
                        "score": float(stats.get("score", 0) or 0),
                        "kills": float(stats.get("kills", 0) or 0),
                        "deaths": float(stats.get("deaths", 0) or 0),
                        "assists": float(stats.get("assists", 0) or 0),
                    }
                )

    player_rows: list[dict[str, Any]] = []
    for riot_id, matches in per_player.items():
        matches.sort(key=lambda item: (item["match_date"], item["match_id"]))
        if len(matches) < min_matches:
            continue

        scores = [item["score"] for item in matches]
        kills = [item["kills"] for item in matches]
        deaths = [item["deaths"] for item in matches]
        assists = [item["assists"] for item in matches]
        recent_window = matches[-5:] if len(matches) >= 5 else matches
        earlier_window = matches[:-5] if len(matches) > 5 else matches

        recent_score_avg = mean([item["score"] for item in recent_window])
        previous_score_avg = mean([item["score"] for item in earlier_window]) if earlier_window else recent_score_avg
        recent_delta_pct = (
            (recent_score_avg - previous_score_avg) / previous_score_avg if previous_score_avg > 0 else 0.0
        )

        score_avg = mean(scores)
        score_sd = stddev(scores)
        score_cv = score_sd / score_avg if score_avg > 0 else 0.0
        q1 = percentile(sorted(scores), 0.25)
        q3 = percentile(sorted(scores), 0.75)
        score_ci_low, score_ci_high = confidence_interval_95(scores)
        zero_round_rate_avg = 0.0

        label, description = label_stability(score_cv, recent_delta_pct, zero_round_rate_avg)
        player_rows.append(
            {
                "riot_id": riot_id,
                "match_count": len(matches),
                "avg_score": score_avg,
                "score_stddev": score_sd,
                "score_cv": score_cv,
                "score_iqr": q3 - q1,
                "avg_kills": mean(kills),
                "kills_stddev": stddev(kills),
                "avg_deaths": mean(deaths),
                "deaths_stddev": stddev(deaths),
                "avg_assists": mean(assists),
                "assists_stddev": stddev(assists),
                "score_ci95_low": score_ci_low,
                "score_ci95_high": score_ci_high,
                "recent_score_avg": recent_score_avg,
                "previous_score_avg": previous_score_avg,
                "recent_score_delta_pct": recent_delta_pct,
                "best_match": max(matches, key=lambda item: item["score"]),
                "worst_match": min(matches, key=lambda item: item["score"]),
                "label": label,
                "description": description,
            }
        )

    player_rows.sort(key=lambda item: (item["score_cv"], -item["match_count"], item["riot_id"]))
    return {
        "min_matches": min_matches,
        "player_count": len(player_rows),
        "players": player_rows,
        "most_stable": player_rows[:10],
        "most_explosive": sorted(player_rows, key=lambda item: (-item["score_cv"], -item["match_count"], item["riot_id"]))[:10],
        "best_recent_trends": sorted(
            player_rows,
            key=lambda item: (-item["recent_score_delta_pct"], -item["match_count"], item["riot_id"]),
        )[:10],
        "worst_recent_trends": sorted(
            player_rows,
            key=lambda item: (item["recent_score_delta_pct"], -item["match_count"], item["riot_id"]),
        )[:10],
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("Stabilite des joueurs")
    lines.append(f"Filtre min_matches: {report['min_matches']}")
    lines.append(f"Joueurs analyses: {report['player_count']}")
    lines.append("")

    sections = [
        ("Top stabilite", report["most_stable"]),
        ("Top explosivite", report["most_explosive"]),
        ("Meilleures tendances recentes", report["best_recent_trends"]),
        ("Pires tendances recentes", report["worst_recent_trends"]),
    ]

    for title, rows in sections:
        lines.append(title)
        for row in rows:
            lines.append(
                f"- {row['riot_id']}: label={row['label']} avg_score={row['avg_score']:.1f} "
                f"std={row['score_stddev']:.1f} cv={row['score_cv']:.3f} "
                f"recent_delta={row['recent_score_delta_pct']:.2%}"
            )
        lines.append("")

    lines.append("Detail complet")
    for row in report["players"]:
        lines.append(
            f"- {row['riot_id']}: matchs={row['match_count']} label={row['label']} avg_score={row['avg_score']:.1f} "
            f"cv={row['score_cv']:.3f} ci95=[{row['score_ci95_low']:.1f}, {row['score_ci95_high']:.1f}] "
            f"recent_delta={row['recent_score_delta_pct']:.2%} "
            f"best={row['best_match']['score']:.0f} worst={row['worst_match']['score']:.0f}"
        )
        lines.append(f"  {row['description']}")

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.matches_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.matches_dir}")

    report = build_report(args.matches_dir, args.min_matches)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Joueurs analyses: {report['player_count']}")


if __name__ == "__main__":
    main()
