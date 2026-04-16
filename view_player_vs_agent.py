#!/usr/bin/env python3
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from tkinter.scrolledtext import ScrolledText
from typing import Any


DEFAULT_REPORT = Path("agent_impact_report.json")


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def build_player_index(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    players = report.get("players", [])
    index: dict[str, dict[str, Any]] = {}
    if not isinstance(players, list):
        return index

    for player in players:
        if isinstance(player, dict):
            riot_id = str(player.get("riot_id") or "")
            if riot_id:
                index[riot_id] = player
    return index


def collect_agents(report: dict[str, Any]) -> list[str]:
    agents: set[str] = set()
    for player in report.get("players", []):
        if not isinstance(player, dict):
            continue
        for row in player.get("agent_impact", []):
            if isinstance(row, dict) and row.get("agent"):
                agents.add(str(row["agent"]))
    return sorted(agents)


def format_result(player: str, agent: str, player_payload: dict[str, Any], agent_row: dict[str, Any] | None) -> str:
    lines = [
        f"Joueur: {player}",
        f"Agent cible: {agent}",
        f"Matchs du joueur retenus: {player_payload.get('match_count')}",
        "",
    ]

    if not agent_row:
        lines.append("Aucune donnée disponible pour ce joueur contre cet agent avec les filtres actuels.")
        return "\n".join(lines)

    interpretation = build_interpretation(player_payload, agent_row)

    lines.extend(
        [
            f"Rounds contre cet agent: {agent_row['rounds_against']}",
            f"Damage total: {agent_row['damage']:.0f}",
            f"Kills: {agent_row['kills']}",
            f"Assists: {agent_row['assists']}",
            f"Damage par round: {agent_row['damage_per_round']:.2f}",
            f"Kills par round: {agent_row['kills_per_round']:.4f}",
            f"Assists par round: {agent_row['assists_per_round']:.4f}",
            f"Kill ou assist par round: {agent_row['kill_or_assist_per_round']:.4f}",
            f"Part des dégâts d'équipe sur cet agent: {agent_row['team_damage_share']:.2%}",
            "",
            "Lecture rapide:",
            interpretation["summary"],
            "",
            "Comparaison au profil habituel du joueur:",
            f"- Damage/round: {agent_row['damage_per_round']:.2f} vs moyenne {interpretation['avg_damage_per_round']:.2f}",
            f"- K+A/round: {agent_row['kill_or_assist_per_round']:.4f} vs moyenne {interpretation['avg_ka_per_round']:.4f}",
            f"- Part des dégâts d'équipe: {agent_row['team_damage_share']:.2%} vs moyenne {interpretation['avg_team_damage_share']:.2%}",
            f"- Rang interne du joueur sur cet agent: {interpretation['rank_text']}",
            "",
        ]
    )

    best_damage = player_payload.get("best_damage_per_round_agent")
    best_share = player_payload.get("best_team_damage_share_agent")
    if isinstance(best_damage, dict):
        lines.append(
            f"Meilleur damage/round global du joueur: {best_damage['agent']} ({best_damage['damage_per_round']:.2f})"
        )
    if isinstance(best_share, dict):
        lines.append(
            f"Meilleure part de dégâts d'équipe: {best_share['agent']} ({best_share['team_damage_share']:.2%})"
        )

    return "\n".join(lines)


def build_interpretation(player_payload: dict[str, Any], agent_row: dict[str, Any]) -> dict[str, Any]:
    rows = [
        row for row in player_payload.get("agent_impact", [])
        if isinstance(row, dict)
    ]
    if not rows:
        return {
            "summary": "- Pas assez de données pour interpréter ce matchup.",
            "avg_damage_per_round": 0.0,
            "avg_ka_per_round": 0.0,
            "avg_team_damage_share": 0.0,
            "rank_text": "indisponible",
        }

    avg_damage_per_round = sum(float(row.get("damage_per_round", 0.0) or 0.0) for row in rows) / len(rows)
    avg_ka_per_round = sum(float(row.get("kill_or_assist_per_round", 0.0) or 0.0) for row in rows) / len(rows)
    avg_team_damage_share = sum(float(row.get("team_damage_share", 0.0) or 0.0) for row in rows) / len(rows)

    sorted_by_dpr = sorted(rows, key=lambda row: float(row.get("damage_per_round", 0.0) or 0.0), reverse=True)
    rank = next((index + 1 for index, row in enumerate(sorted_by_dpr) if row.get("agent") == agent_row.get("agent")), None)
    rank_text = f"{rank}/{len(sorted_by_dpr)} en damage/round" if rank is not None else "indisponible"

    dpr_ratio = ratio_vs_average(float(agent_row.get("damage_per_round", 0.0) or 0.0), avg_damage_per_round)
    ka_ratio = ratio_vs_average(float(agent_row.get("kill_or_assist_per_round", 0.0) or 0.0), avg_ka_per_round)
    share_ratio = ratio_vs_average(float(agent_row.get("team_damage_share", 0.0) or 0.0), avg_team_damage_share)

    if dpr_ratio >= 1.12 and ka_ratio >= 1.08:
        tone = "Cible plutot favorable"
        detail = "Le joueur impacte cet agent au-dessus de son niveau habituel."
    elif dpr_ratio <= 0.90 and ka_ratio <= 0.92:
        tone = "Cible plutot difficile"
        detail = "Le joueur a un impact plus faible que d'habitude contre cet agent."
    else:
        tone = "Matchup plutot neutre"
        detail = "Les métriques sont proches du profil habituel du joueur."

    if share_ratio >= 1.12:
        team_note = "Il prend une part importante des dégâts d'équipe sur cette cible."
    elif share_ratio <= 0.90:
        team_note = "Ses mates prennent relativement plus souvent le relais sur cette cible."
    else:
        team_note = "Sa part des dégâts d'équipe reste dans sa norme."

    return {
        "summary": f"- {tone}. {detail} {team_note}",
        "avg_damage_per_round": avg_damage_per_round,
        "avg_ka_per_round": avg_ka_per_round,
        "avg_team_damage_share": avg_team_damage_share,
        "rank_text": rank_text,
    }


def ratio_vs_average(value: float, average: float) -> float:
    if average <= 0:
        return 1.0
    return value / average


class PlayerVsAgentApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Joueur vs Agent")
        self.root.geometry("900x680")

        self.report_path_var = tk.StringVar(value=str(DEFAULT_REPORT.resolve()))
        self.player_var = tk.StringVar()
        self.agent_var = tk.StringVar()

        self.report: dict[str, Any] = {}
        self.player_index: dict[str, dict[str, Any]] = {}
        self.players: list[str] = []
        self.agents: list[str] = []

        self._build_ui()
        self.load_report()

    def _build_ui(self) -> None:
        container = tk.Frame(self.root, padx=12, pady=12)
        container.pack(fill="both", expand=True)

        tk.Label(container, text="Rapport d'impact").grid(row=0, column=0, sticky="w")
        tk.Entry(container, textvariable=self.report_path_var, width=90).grid(row=1, column=0, columnspan=3, sticky="ew")

        tk.Button(container, text="Recharger", command=self.load_report).grid(row=1, column=3, sticky="ew", padx=(8, 0))

        tk.Label(container, text="Joueur").grid(row=2, column=0, sticky="w", pady=(12, 0))
        self.player_listbox = tk.Listbox(container, exportselection=False, height=14)
        self.player_listbox.grid(row=3, column=0, sticky="nsew", padx=(0, 8))
        self.player_listbox.bind("<<ListboxSelect>>", self.on_player_select)

        tk.Label(container, text="Agent").grid(row=2, column=1, sticky="w", pady=(12, 0))
        self.agent_listbox = tk.Listbox(container, exportselection=False, height=14)
        self.agent_listbox.grid(row=3, column=1, sticky="nsew", padx=(0, 8))
        self.agent_listbox.bind("<<ListboxSelect>>", self.on_agent_select)

        action_frame = tk.Frame(container)
        action_frame.grid(row=3, column=2, sticky="new")
        tk.Button(action_frame, text="Afficher", command=self.show_result, width=18).pack(anchor="nw")

        self.result_text = ScrolledText(container, wrap="word", font=("Consolas", 10))
        self.result_text.grid(row=4, column=0, columnspan=4, sticky="nsew", pady=(12, 0))

        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        container.columnconfigure(2, weight=0)
        container.columnconfigure(3, weight=0)
        container.rowconfigure(3, weight=0)
        container.rowconfigure(4, weight=1)

    def load_report(self) -> None:
        try:
            report_path = Path(self.report_path_var.get().strip())
            if not report_path.is_file():
                raise FileNotFoundError(
                    f"Rapport introuvable: {report_path}. Lance d'abord analyze_agent_impact.py."
                )

            self.report = load_json(report_path)
            self.player_index = build_player_index(self.report)
            self.players = sorted(self.player_index.keys())
            self.agents = collect_agents(self.report)

            self.player_listbox.delete(0, tk.END)
            for player in self.players:
                self.player_listbox.insert(tk.END, player)

            self.agent_listbox.delete(0, tk.END)
            for agent in self.agents:
                self.agent_listbox.insert(tk.END, agent)

            self.result_text.delete("1.0", tk.END)
            self.result_text.insert(
                tk.END,
                "Choisis un joueur puis un agent pour voir les métriques d'impact.",
            )
        except Exception as exc:
            messagebox.showerror("Erreur", str(exc))

    def on_player_select(self, _event=None) -> None:
        selection = self.player_listbox.curselection()
        if selection:
            self.player_var.set(self.player_listbox.get(selection[0]))

    def on_agent_select(self, _event=None) -> None:
        selection = self.agent_listbox.curselection()
        if selection:
            self.agent_var.set(self.agent_listbox.get(selection[0]))

    def show_result(self) -> None:
        player = self.player_var.get().strip()
        agent = self.agent_var.get().strip()

        if not player or not agent:
            messagebox.showwarning("Sélection manquante", "Sélectionne un joueur et un agent.")
            return

        player_payload = self.player_index.get(player)
        if not player_payload:
            messagebox.showerror("Erreur", f"Joueur introuvable dans le rapport: {player}")
            return

        agent_row = None
        for row in player_payload.get("agent_impact", []):
            if isinstance(row, dict) and str(row.get("agent") or "") == agent:
                agent_row = row
                break

        self.result_text.delete("1.0", tk.END)
        self.result_text.insert(tk.END, format_result(player, agent, player_payload, agent_row))


def main() -> None:
    root = tk.Tk()
    PlayerVsAgentApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
