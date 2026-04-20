#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyse les synergies duo/trio depuis matches_output avec IC, tailles d'effet et correction BH."
    )
    parser.add_argument("--matches-dir", type=Path, default=Path("matches_output"))
    parser.add_argument("--output-json", type=Path, default=Path("synergy_report.json"))
    parser.add_argument("--output-txt", type=Path, default=Path("synergy_report.txt"))
    parser.add_argument("--min-shared-matches", type=int, default=5)
    parser.add_argument("--max-group-size", type=int, default=3, choices=[2, 3])
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total <= 0:
        return (0.0, 0.0)
    phat = successes / total
    denom = 1 + (z * z) / total
    center = (phat + (z * z) / (2 * total)) / denom
    margin = (z / denom) * math.sqrt((phat * (1 - phat) / total) + ((z * z) / (4 * total * total)))
    return (max(0.0, center - margin), min(1.0, center + margin))


def cohen_h(observed_rate: float, expected_rate: float) -> float:
    obs = min(max(observed_rate, 1e-9), 1 - 1e-9)
    exp = min(max(expected_rate, 1e-9), 1 - 1e-9)
    return 2 * math.asin(math.sqrt(obs)) - 2 * math.asin(math.sqrt(exp))


def p_value_one_proportion(successes: int, total: int, expected_rate: float) -> float:
    if total <= 0:
        return 1.0
    expected_rate = min(max(expected_rate, 1e-9), 1 - 1e-9)
    observed_rate = successes / total
    variance = expected_rate * (1 - expected_rate) / total
    if variance <= 0:
        return 1.0
    z_score = (observed_rate - expected_rate) / math.sqrt(variance)
    return math.erfc(abs(z_score) / math.sqrt(2.0))


def benjamini_hochberg(rows: list[dict[str, Any]]) -> None:
    indexed = sorted(enumerate(rows), key=lambda item: float(item[1]["p_value"]))
    m = len(indexed)
    adjusted = [1.0] * m
    running = 1.0
    for reverse_rank, (original_index, row) in enumerate(reversed(indexed), start=1):
        rank = m - reverse_rank + 1
        p_value = float(row["p_value"])
        candidate = min(running, p_value * m / rank)
        running = candidate
        adjusted[rank - 1] = candidate
    for rank, (original_index, _row) in enumerate(indexed, start=1):
        rows[original_index]["q_value"] = adjusted[rank - 1]


def effect_label(effect_size_h: float) -> str:
    magnitude = abs(effect_size_h)
    if magnitude < 0.20:
        return "effet minime"
    if magnitude < 0.50:
        return "effet faible"
    if magnitude < 0.80:
        return "effet moyen"
    return "effet fort"


def verdict_label(win_rate_lift: float, q_value: float, shared_matches: int) -> str:
    if shared_matches < 5:
        return "echantillon faible"
    if q_value < 0.05 and win_rate_lift > 0:
        return "synergie positive"
    if q_value < 0.05 and win_rate_lift < 0:
        return "synergie negative"
    return "non concluant"


def build_report(matches_dir: Path, min_shared_matches: int, max_group_size: int) -> dict[str, Any]:
    player_baselines: dict[str, dict[str, float]] = defaultdict(lambda: {"matches": 0.0, "wins": 0.0, "avg_score_sum": 0.0})
    group_stats: dict[tuple[int, tuple[str, ...]], dict[str, float]] = defaultdict(
        lambda: {"shared_matches": 0.0, "wins": 0.0, "member_score_sum": 0.0, "team_score_sum": 0.0}
    )

    for summary_file in sorted(matches_dir.glob("*/match_summary.json")):
        summary = load_json(summary_file)
        teams = summary.get("teams")
        winning_team = None
        if isinstance(teams, list):
            for team in teams:
                if isinstance(team, dict) and team.get("won") is True:
                    winning_team = str(team.get("team_id") or "")
                    break

        team_compositions = summary.get("team_compositions")
        if not isinstance(team_compositions, dict):
            continue

        for team_name, players in team_compositions.items():
            if not isinstance(players, list):
                continue
            riot_ids = []
            member_score_total = 0.0
            for player in players:
                if not isinstance(player, dict):
                    continue
                riot_id = str(player.get("riot_id") or "")
                stats = player.get("match_stats")
                if not riot_id or not isinstance(stats, dict):
                    continue
                score = float(stats.get("score", 0) or 0)
                riot_ids.append(riot_id)
                member_score_total += score
                player_baselines[riot_id]["matches"] += 1
                player_baselines[riot_id]["wins"] += 1 if str(team_name) == winning_team else 0
                player_baselines[riot_id]["avg_score_sum"] += score

            riot_ids = sorted(set(riot_ids))
            for group_size in range(2, max_group_size + 1):
                if len(riot_ids) < group_size:
                    continue
                for combo in combinations(riot_ids, group_size):
                    key = (group_size, combo)
                    group_stats[key]["shared_matches"] += 1
                    group_stats[key]["wins"] += 1 if str(team_name) == winning_team else 0
                    combo_score = 0.0
                    for player in players:
                        if isinstance(player, dict) and str(player.get("riot_id") or "") in combo:
                            stats = player.get("match_stats")
                            if isinstance(stats, dict):
                                combo_score += float(stats.get("score", 0) or 0)
                    group_stats[key]["member_score_sum"] += combo_score
                    group_stats[key]["team_score_sum"] += member_score_total

    rows: list[dict[str, Any]] = []
    for (group_size, combo), stats in group_stats.items():
        shared_matches = int(stats["shared_matches"])
        if shared_matches < min_shared_matches:
            continue
        wins = int(stats["wins"])
        observed_win_rate = wins / shared_matches if shared_matches else 0.0
        member_baselines = []
        member_score_baselines = []
        for riot_id in combo:
            baseline = player_baselines[riot_id]
            matches = float(baseline["matches"])
            member_baselines.append((baseline["wins"] / matches) if matches else 0.0)
            member_score_baselines.append((baseline["avg_score_sum"] / matches) if matches else 0.0)

        expected_win_rate = sum(member_baselines) / len(member_baselines) if member_baselines else 0.0
        avg_member_score_together = float(stats["member_score_sum"]) / shared_matches if shared_matches else 0.0
        avg_member_score_baseline = sum(member_score_baselines)
        score_lift_pct = (
            (avg_member_score_together - avg_member_score_baseline) / avg_member_score_baseline
            if avg_member_score_baseline > 0
            else 0.0
        )

        ci_low, ci_high = wilson_interval(wins, shared_matches)
        p_value = p_value_one_proportion(wins, shared_matches, expected_win_rate)
        effect_size_h = cohen_h(observed_win_rate, expected_win_rate)

        rows.append(
            {
                "group_size": group_size,
                "players": list(combo),
                "shared_matches": shared_matches,
                "wins": wins,
                "observed_win_rate": observed_win_rate,
                "expected_win_rate": expected_win_rate,
                "win_rate_lift": observed_win_rate - expected_win_rate,
                "win_rate_ci95_low": ci_low,
                "win_rate_ci95_high": ci_high,
                "avg_member_score_together": avg_member_score_together,
                "avg_member_score_baseline": avg_member_score_baseline,
                "score_lift_pct": score_lift_pct,
                "p_value": p_value,
                "effect_size_h": effect_size_h,
                "effect_label": effect_label(effect_size_h),
            }
        )

    benjamini_hochberg(rows)
    for row in rows:
        row["verdict"] = verdict_label(float(row["win_rate_lift"]), float(row["q_value"]), int(row["shared_matches"]))

    rows.sort(
        key=lambda item: (
            item["group_size"],
            -1 * float(item["win_rate_lift"]),
            float(item["q_value"]),
            -1 * int(item["shared_matches"]),
        )
    )
    top_positive = sorted(
        [row for row in rows if row["verdict"] == "synergie positive"],
        key=lambda item: (-float(item["win_rate_lift"]), float(item["q_value"]), -int(item["shared_matches"])),
    )[:20]
    top_negative = sorted(
        [row for row in rows if row["verdict"] == "synergie negative"],
        key=lambda item: (float(item["win_rate_lift"]), float(item["q_value"]), -int(item["shared_matches"])),
    )[:20]

    return {
        "min_shared_matches": min_shared_matches,
        "max_group_size": max_group_size,
        "combo_count": len(rows),
        "combos": rows,
        "top_positive": top_positive,
        "top_negative": top_negative,
    }


def write_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_txt(path: Path, report: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("Synergies duo/trio")
    lines.append(
        f"Filtres: min_shared_matches={report['min_shared_matches']}, max_group_size={report['max_group_size']}"
    )
    lines.append(f"Combinaisons analysees: {report['combo_count']}")
    lines.append("")

    sections = [("Top synergies positives", report["top_positive"]), ("Top synergies negatives", report["top_negative"])]
    for title, rows in sections:
        lines.append(title)
        for row in rows:
            lines.append(
                f"- {' + '.join(row['players'])}: matchs={row['shared_matches']} "
                f"win={row['observed_win_rate']:.2%} attendu={row['expected_win_rate']:.2%} "
                f"lift={row['win_rate_lift']:.2%} q={row['q_value']:.4f} "
                f"effet={row['effect_label']} score_lift={row['score_lift_pct']:.2%}"
            )
        lines.append("")

    lines.append("Detail complet")
    for row in report["combos"]:
        lines.append(
            f"- taille={row['group_size']} | {' + '.join(row['players'])}: matchs={row['shared_matches']} "
            f"win={row['observed_win_rate']:.2%} ci95=[{row['win_rate_ci95_low']:.2%}, {row['win_rate_ci95_high']:.2%}] "
            f"attendu={row['expected_win_rate']:.2%} lift={row['win_rate_lift']:.2%} "
            f"q={row['q_value']:.4f} verdict={row['verdict']} score_lift={row['score_lift_pct']:.2%}"
        )

    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    if not args.matches_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.matches_dir}")

    report = build_report(args.matches_dir, args.min_shared_matches, args.max_group_size)
    write_report_json(args.output_json, report)
    write_report_txt(args.output_txt, report)

    print(f"Rapport JSON ecrit dans: {args.output_json.resolve()}")
    print(f"Rapport texte ecrit dans: {args.output_txt.resolve()}")
    print(f"Combinaisons analysees: {report['combo_count']}")


if __name__ == "__main__":
    main()
