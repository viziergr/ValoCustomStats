#!/usr/bin/env python3
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from tkinter.scrolledtext import ScrolledText
from typing import Any


DEFAULT_REPORT = Path("player_agent_matchups_report.json")
MIN_MATCHES_IN_LIST = 10


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def build_profile_index(report: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    index: dict[tuple[str, str], dict[str, Any]] = {}
    for profile in report.get("profiles", []):
        if not isinstance(profile, dict):
            continue
        riot_id = str(profile.get("riot_id") or "")
        played_agent = str(profile.get("played_agent") or "")
        if riot_id and played_agent:
            index[(riot_id, played_agent)] = profile
    return index


def collect_players(index: dict[tuple[str, str], dict[str, Any]], min_matches: int = MIN_MATCHES_IN_LIST) -> list[str]:
    players = {
        riot_id
        for (riot_id, _agent), profile in index.items()
        if int(profile.get("match_count", 0) or 0) >= min_matches
    }
    return sorted(players)


def collect_played_agents(index: dict[tuple[str, str], dict[str, Any]], riot_id: str) -> list[str]:
    return sorted({agent for player, agent in index.keys() if player == riot_id})


def collect_enemy_agents(profile: dict[str, Any]) -> list[str]:
    rows = profile.get("vs_enemy_agents", [])
    if not isinstance(rows, list):
        return []
    return sorted(str(row.get("enemy_agent") or "") for row in rows if isinstance(row, dict) and row.get("enemy_agent"))


def collect_enemy_agents_for_player(index: dict[tuple[str, str], dict[str, Any]], riot_id: str) -> list[str]:
    enemy_agents: set[str] = set()
    for (player, _played_agent), profile in index.items():
        if player != riot_id:
            continue
        enemy_agents.update(collect_enemy_agents(profile))
    return sorted(enemy_agents)


def build_aggregate_profile(index: dict[tuple[str, str], dict[str, Any]], riot_id: str) -> dict[str, Any] | None:
    profiles = [profile for (player, _agent), profile in index.items() if player == riot_id]
    if not profiles:
        return None

    total_match_count = sum(int(profile.get("match_count", 0) or 0) for profile in profiles)
    total_round_count = sum(int(profile.get("round_count", 0) or 0) for profile in profiles)
    if total_round_count <= 0:
        total_round_count = 1

    enemy_totals: dict[str, dict[str, float]] = {}
    for profile in profiles:
        for row in profile.get("vs_enemy_agents", []):
            if not isinstance(row, dict):
                continue
            enemy_agent = str(row.get("enemy_agent") or "")
            if not enemy_agent:
                continue
            target = enemy_totals.setdefault(
                enemy_agent,
                {
                    "rounds_against": 0.0,
                    "damage": 0.0,
                    "kills": 0.0,
                    "assists": 0.0,
                    "impact_rounds": 0.0,
                    "team_damage_weighted": 0.0,
                    "team_damage_share_weight": 0.0,
                },
            )
            rounds_against = float(row.get("rounds_against", 0) or 0)
            target["rounds_against"] += rounds_against
            target["damage"] += float(row.get("damage", 0.0) or 0.0)
            target["kills"] += float(row.get("kills", 0) or 0)
            target["assists"] += float(row.get("assists", 0) or 0)
            target["impact_rounds"] += float(row.get("impact_rounds", 0) or 0)
            target["team_damage_weighted"] += float(row.get("team_damage_share", 0.0) or 0.0) * rounds_against
            target["team_damage_share_weight"] += rounds_against

    vs_rows: list[dict[str, Any]] = []
    for enemy_agent, totals in enemy_totals.items():
        rounds_against = totals["rounds_against"]
        if rounds_against <= 0:
            continue
        team_damage_share = (
            totals["team_damage_weighted"] / totals["team_damage_share_weight"]
            if totals["team_damage_share_weight"] > 0
            else 0.0
        )
        vs_rows.append(
            {
                "enemy_agent": enemy_agent,
                "rounds_against": int(rounds_against),
                "damage": totals["damage"],
                "kills": int(totals["kills"]),
                "assists": int(totals["assists"]),
                "impact_rounds": int(totals["impact_rounds"]),
                "damage_per_round": totals["damage"] / rounds_against,
                "kills_per_round": totals["kills"] / rounds_against,
                "assists_per_round": totals["assists"] / rounds_against,
                "kill_or_assist_per_round": (totals["kills"] + totals["assists"]) / rounds_against,
                "impact_round_rate": totals["impact_rounds"] / rounds_against,
                "team_damage_share": team_damage_share,
            }
        )

    total_rounds_against = sum(float(row["rounds_against"]) for row in vs_rows)
    total_impact_rounds = sum(float(row["impact_rounds"]) for row in vs_rows)
    for row in vs_rows:
        selected_rounds = float(row["rounds_against"])
        selected_impacts = float(row["impact_rounds"])
        other_rounds = max(total_rounds_against - selected_rounds, 0.0)
        other_impacts = max(total_impact_rounds - selected_impacts, 0.0)
        if total_rounds_against > 0:
            # Same 2x2 test logic as the report, recomputed on the aggregate profile.
            import math

            a = selected_impacts
            b = max(selected_rounds - selected_impacts, 0.0)
            c = other_impacts
            d = max(other_rounds - other_impacts, 0.0)
            total = a + b + c + d
            row1 = a + b
            row2 = c + d
            col1 = a + c
            col2 = b + d
            expected = [
                (row1 * col1) / total if total else 0.0,
                (row1 * col2) / total if total else 0.0,
                (row2 * col1) / total if total else 0.0,
                (row2 * col2) / total if total else 0.0,
            ]
            chi_square = 0.0
            for obs, exp in zip([a, b, c, d], expected):
                if exp > 0:
                    chi_square += ((obs - exp) ** 2) / exp
            p_value = math.erfc(math.sqrt(chi_square / 2.0)) if chi_square > 0 else 1.0
            phi = math.sqrt(chi_square / total) if total > 0 else 0.0
            if (a * d) < (b * c):
                phi *= -1.0
            expected_min = min(expected) if expected else 0.0
            if selected_rounds < 30:
                significance_label = "echantillon trop faible"
            elif expected_min < 5:
                significance_label = "test fragile"
            elif p_value < 0.01:
                significance_label = "signal tres solide"
            elif p_value < 0.05:
                significance_label = "signal probable"
            else:
                significance_label = "non concluant"
            magnitude = abs(phi)
            if magnitude < 0.10:
                effect_size_label = "effet minime"
            elif magnitude < 0.30:
                effect_size_label = "effet faible"
            elif magnitude < 0.50:
                effect_size_label = "effet moyen"
            else:
                effect_size_label = "effet fort"
            row["chi_square"] = chi_square
            row["p_value"] = p_value
            row["phi"] = phi
            row["expected_min"] = expected_min
            row["significance_label"] = significance_label
            row["effect_size_label"] = effect_size_label

    vs_rows.sort(key=lambda row: (-float(row.get("damage_per_round", 0.0) or 0.0), row["enemy_agent"]))

    total_score = sum(
        float(profile.get("avg_round_score", 0.0) or 0.0) * int(profile.get("round_count", 0) or 0)
        for profile in profiles
    )
    total_kills = sum(
        float(profile.get("avg_round_kills", 0.0) or 0.0) * int(profile.get("round_count", 0) or 0)
        for profile in profiles
    )
    total_damage = sum(
        float(profile.get("damage_per_round_overall", 0.0) or 0.0) * int(profile.get("round_count", 0) or 0)
        for profile in profiles
    )
    total_zero_rounds = sum(
        float(profile.get("zero_round_rate", 0.0) or 0.0) * int(profile.get("round_count", 0) or 0)
        for profile in profiles
    )
    weighted_headshots = sum(
        float(profile.get("headshot_rate", 0.0) or 0.0) * int(profile.get("round_count", 0) or 0)
        for profile in profiles
    )

    return {
        "riot_id": riot_id,
        "played_agent": "Tous agents",
        "match_count": total_match_count,
        "round_count": total_round_count,
        "avg_round_score": total_score / total_round_count,
        "avg_round_kills": total_kills / total_round_count,
        "damage_per_round_overall": total_damage / total_round_count,
        "zero_round_rate": total_zero_rounds / total_round_count,
        "headshot_rate": weighted_headshots / total_round_count,
        "vs_enemy_agents": vs_rows,
        "best_enemy_matchup": vs_rows[0] if vs_rows else None,
    }


def build_interpretation(profile: dict[str, Any], matchup: dict[str, Any]) -> dict[str, Any]:
    rows = [row for row in profile.get("vs_enemy_agents", []) if isinstance(row, dict)]
    if not rows:
        return {
            "summary": "- Pas assez de donnees pour interpreter ce matchup.",
            "avg_dpr": 0.0,
            "avg_ka": 0.0,
            "avg_share": 0.0,
            "rank_text": "indisponible",
        }

    avg_dpr = sum(float(row.get("damage_per_round", 0.0) or 0.0) for row in rows) / len(rows)
    avg_ka = sum(float(row.get("kill_or_assist_per_round", 0.0) or 0.0) for row in rows) / len(rows)
    avg_share = sum(float(row.get("team_damage_share", 0.0) or 0.0) for row in rows) / len(rows)

    ranked = sorted(rows, key=lambda row: float(row.get("damage_per_round", 0.0) or 0.0), reverse=True)
    rank = next((i + 1 for i, row in enumerate(ranked) if row.get("enemy_agent") == matchup.get("enemy_agent")), None)
    rank_text = f"{rank}/{len(ranked)} en damage/round" if rank is not None else "indisponible"

    dpr = float(matchup.get("damage_per_round", 0.0) or 0.0)
    ka = float(matchup.get("kill_or_assist_per_round", 0.0) or 0.0)
    share = float(matchup.get("team_damage_share", 0.0) or 0.0)

    if avg_dpr > 0 and dpr >= avg_dpr * 1.12 and ka >= avg_ka * 1.08:
        summary = "- Matchup favorable: ce profil surperforme ici par rapport au reste de ses matchups ennemis."
    elif avg_dpr > 0 and dpr <= avg_dpr * 0.90 and ka <= avg_ka * 0.92:
        summary = "- Matchup difficile: ce profil impacte moins cette cible que d'habitude."
    else:
        summary = "- Matchup plutot neutre: les metriques restent proches du profil habituel sur cet agent."

    if avg_share > 0:
        if share >= avg_share * 1.12:
            summary += " Il prend une grosse part des degats d'equipe sur cette cible."
        elif share <= avg_share * 0.90:
            summary += " Les mates semblent davantage prendre le relais sur cette cible."
        else:
            summary += " Sa part des degats d'equipe reste dans sa norme."

    return {
        "summary": summary,
        "avg_dpr": avg_dpr,
        "avg_ka": avg_ka,
        "avg_share": avg_share,
        "rank_text": rank_text,
    }


def build_significance_comment(matchup: dict[str, Any]) -> str:
    label = str(matchup.get("significance_label") or "").strip()
    p_value = float(matchup.get("p_value", 1.0) or 1.0)
    phi = float(matchup.get("phi", 0.0) or 0.0)
    expected_min = float(matchup.get("expected_min", 0.0) or 0.0)
    effect_label = str(matchup.get("effect_size_label") or "").strip()

    if not label:
        return "- Test khi-deux indisponible dans ce rapport."

    direction = "plus souvent impactant que sa base habituelle" if phi > 0 else "moins souvent impactant que sa base habituelle"
    if label == "signal tres solide":
        return (
            f"- Khi-deux: signal tres solide (p={p_value:.4f}). Sur ce matchup, ce profil est {direction}. "
            f"Taille d'effet phi={abs(phi):.3f} ({effect_label or 'effet inconnu'})."
        )
    if label == "signal probable":
        return (
            f"- Khi-deux: signal probable (p={p_value:.4f}), avec phi={abs(phi):.3f} "
            f"({effect_label or 'effet inconnu'})."
        )
    if label == "test fragile":
        return (
            f"- Khi-deux: test fragile. Les effectifs attendus sont trop bas "
            f"(minimum attendu={expected_min:.2f})."
        )
    if label == "echantillon trop faible":
        return "- Khi-deux: echantillon trop faible pour tirer une conclusion propre."
    return f"- Khi-deux: non concluant (p={p_value:.4f}). Le matchup ne se distingue pas clairement du reste."


def format_result(
    riot_id: str,
    played_agent: str,
    enemy_agent: str,
    profile: dict[str, Any],
    matchup: dict[str, Any] | None,
) -> str:
    match_count = int(profile.get("match_count", 0) or 0)
    round_count = int(profile.get("round_count", 0) or 0)
    avg_round_score = float(profile.get("avg_round_score", 0.0) or 0.0)
    avg_round_kills = float(profile.get("avg_round_kills", 0.0) or 0.0)
    damage_per_round = float(profile.get("damage_per_round_overall", 0.0) or 0.0)
    zero_round_rate = float(profile.get("zero_round_rate", 0.0) or 0.0)
    headshot_rate = float(profile.get("headshot_rate", 0.0) or 0.0)

    total_score = avg_round_score * round_count
    total_kills = avg_round_kills * round_count
    total_damage = damage_per_round * round_count
    avg_score_per_match = total_score / match_count if match_count else 0.0
    avg_kills_per_match = total_kills / match_count if match_count else 0.0
    avg_damage_per_match = total_damage / match_count if match_count else 0.0

    lines = [
        f"Joueur: {riot_id}",
        f"Agent joue: {played_agent}",
        f"Agent ennemi: {enemy_agent or 'non selectionne'}",
        f"Matchs retenus sur ce profil: {match_count}",
        f"Rounds retenus sur ce profil: {round_count}",
        "",
        "Profil general avec cet agent:",
        f"- Score total estime: {total_score:.0f}",
        f"- Kills totaux estimes: {total_kills:.0f}",
        f"- Damage total estime: {total_damage:.0f}",
        f"- Score moyen par match: {avg_score_per_match:.2f}",
        f"- Kills moyens par match: {avg_kills_per_match:.2f}",
        f"- Damage moyen par match: {avg_damage_per_match:.2f}",
        f"- Score moyen par round: {avg_round_score:.2f}",
        f"- Kills moyens par round: {avg_round_kills:.3f}",
        f"- Damage moyen par round: {damage_per_round:.2f}",
        f"- Zero round rate: {zero_round_rate:.2%}",
        f"- Headshot rate: {headshot_rate:.2%}",
        "",
    ]

    if not matchup:
        lines.append("Aucun agent ennemi selectionne: affichage du profil global uniquement.")
        return "\n".join(lines)

    interp = build_interpretation(profile, matchup)
    lines.extend(
        [
            "Matchup cible:",
            f"- Rounds contre cet agent: {int(matchup.get('rounds_against', 0) or 0)}",
            f"- Damage total: {float(matchup.get('damage', 0.0) or 0.0):.0f}",
            f"- Kills: {int(matchup.get('kills', 0) or 0)}",
            f"- Assists: {int(matchup.get('assists', 0) or 0)}",
            f"- Damage/round: {float(matchup.get('damage_per_round', 0.0) or 0.0):.2f}",
            f"- Kills/round: {float(matchup.get('kills_per_round', 0.0) or 0.0):.4f}",
            f"- Assists/round: {float(matchup.get('assists_per_round', 0.0) or 0.0):.4f}",
            f"- K+A/round: {float(matchup.get('kill_or_assist_per_round', 0.0) or 0.0):.4f}",
            f"- Rounds avec kill/assist: {int(matchup.get('impact_rounds', 0) or 0)}",
            f"- Taux de rounds impactants: {float(matchup.get('impact_round_rate', 0.0) or 0.0):.2%}",
            f"- Part des degats d'equipe: {float(matchup.get('team_damage_share', 0.0) or 0.0):.2%}",
            "",
            "Lecture rapide:",
            interp["summary"],
            build_significance_comment(matchup),
            "",
            "Comparaison au profil du joueur avec cet agent:",
            f"- Damage/round: {float(matchup.get('damage_per_round', 0.0) or 0.0):.2f} vs moyenne {interp['avg_dpr']:.2f}",
            f"- K+A/round: {float(matchup.get('kill_or_assist_per_round', 0.0) or 0.0):.4f} vs moyenne {interp['avg_ka']:.4f}",
            f"- Part des degats d'equipe: {float(matchup.get('team_damage_share', 0.0) or 0.0):.2%} vs moyenne {interp['avg_share']:.2%}",
            f"- Rang interne: {interp['rank_text']}",
            f"- p-value: {float(matchup.get('p_value', 1.0) or 1.0):.4f}",
            f"- Effet phi: {float(matchup.get('phi', 0.0) or 0.0):.3f}",
            f"- Lecture de l'effet: {str(matchup.get('effect_size_label') or 'indisponible')}",
        ]
    )

    best = profile.get("best_enemy_matchup")
    if isinstance(best, dict):
        lines.extend(
            [
                "",
                f"Meilleur matchup global pour {played_agent}: {best.get('enemy_agent')} "
                f"(damage/round={float(best.get('damage_per_round', 0.0) or 0.0):.2f})",
            ]
        )

    return "\n".join(lines)


class PlayerAgentVsAgentApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Joueur + agent vs agent ennemi")
        self.root.geometry("980x760")

        self.report_path_var = tk.StringVar(value=str(DEFAULT_REPORT.resolve()))
        self.report: dict[str, Any] = {}
        self.index: dict[tuple[str, str], dict[str, Any]] = {}
        self.players: list[str] = []

        self._build_ui()
        self.load_report()

    def _build_ui(self) -> None:
        container = tk.Frame(self.root, padx=12, pady=12)
        container.pack(fill="both", expand=True)

        tk.Label(container, text="Rapport player_agent_matchups").grid(row=0, column=0, sticky="w")
        self.report_entry = tk.Entry(container, textvariable=self.report_path_var, width=95)
        self.report_entry.grid(row=1, column=0, columnspan=3, sticky="ew")
        tk.Button(container, text="Recharger", command=self.load_report).grid(row=1, column=3, sticky="ew", padx=(8, 0))

        tk.Label(container, text="Joueur").grid(row=2, column=0, sticky="w", pady=(12, 0))
        tk.Label(container, text="Agent joue").grid(row=2, column=1, sticky="w", pady=(12, 0))
        tk.Label(container, text="Agent ennemi").grid(row=2, column=2, sticky="w", pady=(12, 0))

        self.player_listbox = tk.Listbox(container, exportselection=False, height=14)
        self.played_agent_listbox = tk.Listbox(container, exportselection=False, height=14)
        self.enemy_agent_listbox = tk.Listbox(container, exportselection=False, height=14)
        self.player_listbox.grid(row=3, column=0, sticky="nsew", padx=(0, 8))
        self.played_agent_listbox.grid(row=3, column=1, sticky="nsew", padx=(0, 8))
        self.enemy_agent_listbox.grid(row=3, column=2, sticky="nsew", padx=(0, 8))

        self.player_listbox.bind("<<ListboxSelect>>", self.on_player_select)
        self.played_agent_listbox.bind("<<ListboxSelect>>", self.on_played_agent_select)

        tk.Button(container, text="Afficher", command=self.show_result).grid(row=3, column=3, sticky="new")

        self.result_text = ScrolledText(container, wrap="word", font=("Consolas", 10))
        self.result_text.grid(row=4, column=0, columnspan=4, sticky="nsew", pady=(12, 0))

        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        container.columnconfigure(2, weight=1)
        container.columnconfigure(3, weight=0)
        container.rowconfigure(3, weight=0)
        container.rowconfigure(4, weight=1)

    def load_report(self) -> None:
        try:
            report_path = Path(self.report_path_var.get().strip())
            if not report_path.is_file():
                raise FileNotFoundError(
                    f"Rapport introuvable: {report_path}. Lance d'abord analyze_player_agent_matchups.py."
                )
            self.report = load_json(report_path)
            self.index = build_profile_index(self.report)
            self.players = collect_players(self.index)

            self.player_listbox.delete(0, tk.END)
            self.played_agent_listbox.delete(0, tk.END)
            self.enemy_agent_listbox.delete(0, tk.END)

            for player in self.players:
                self.player_listbox.insert(tk.END, player)

            self.result_text.delete("1.0", tk.END)
            self.result_text.insert(
                tk.END,
                "Choisis un joueur. L'agent joue et l'agent ennemi sont optionnels.",
            )
        except Exception as exc:
            messagebox.showerror("Erreur", str(exc))

    def on_player_select(self, _event=None) -> None:
        selection = self.player_listbox.curselection()
        if not selection:
            return
        riot_id = self.player_listbox.get(selection[0])
        played_agents = collect_played_agents(self.index, riot_id)
        self.played_agent_listbox.delete(0, tk.END)
        self.enemy_agent_listbox.delete(0, tk.END)
        for agent in played_agents:
            self.played_agent_listbox.insert(tk.END, agent)
        for enemy_agent in collect_enemy_agents_for_player(self.index, riot_id):
            self.enemy_agent_listbox.insert(tk.END, enemy_agent)

    def on_played_agent_select(self, _event=None) -> None:
        player_selection = self.player_listbox.curselection()
        agent_selection = self.played_agent_listbox.curselection()
        if not player_selection:
            return
        riot_id = self.player_listbox.get(player_selection[0])
        self.enemy_agent_listbox.delete(0, tk.END)
        if not agent_selection:
            for enemy_agent in collect_enemy_agents_for_player(self.index, riot_id):
                self.enemy_agent_listbox.insert(tk.END, enemy_agent)
            return
        played_agent = self.played_agent_listbox.get(agent_selection[0])
        profile = self.index.get((riot_id, played_agent))
        if profile:
            for enemy_agent in collect_enemy_agents(profile):
                self.enemy_agent_listbox.insert(tk.END, enemy_agent)

    def show_result(self) -> None:
        player_selection = self.player_listbox.curselection()
        played_agent_selection = self.played_agent_listbox.curselection()
        enemy_agent_selection = self.enemy_agent_listbox.curselection()

        if not player_selection:
            messagebox.showwarning("Selection manquante", "Selectionne au moins un joueur.")
            return

        riot_id = self.player_listbox.get(player_selection[0])
        played_agent = self.played_agent_listbox.get(played_agent_selection[0]) if played_agent_selection else ""
        enemy_agent = self.enemy_agent_listbox.get(enemy_agent_selection[0]) if enemy_agent_selection else ""

        if played_agent:
            profile = self.index.get((riot_id, played_agent))
        else:
            profile = build_aggregate_profile(self.index, riot_id)
        if not profile:
            messagebox.showerror("Erreur", "Profil introuvable dans le rapport.")
            return

        matchup = None
        if enemy_agent:
            for row in profile.get("vs_enemy_agents", []):
                if isinstance(row, dict) and str(row.get("enemy_agent") or "") == enemy_agent:
                    matchup = row
                    break

        self.result_text.delete("1.0", tk.END)
        self.result_text.insert(
            tk.END,
            format_result(riot_id, played_agent or "Tous agents", enemy_agent, profile, matchup),
        )


def main() -> None:
    root = tk.Tk()
    PlayerAgentVsAgentApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
