#!/usr/bin/env python3
from __future__ import annotations

import json
import tkinter as tk
from collections import Counter
from pathlib import Path
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from typing import Any


def normalize_riot_id(value: str) -> str:
    return value.strip().casefold()


def load_json(file_path: Path) -> dict[str, Any]:
    return json.loads(file_path.read_text(encoding="utf-8"))


def find_player_matches(base_dir: Path, riot_id: str) -> list[dict[str, Any]]:
    if not base_dir.is_dir():
        raise FileNotFoundError(f"Dossier introuvable: {base_dir}")

    normalized_target = normalize_riot_id(riot_id)
    results: list[dict[str, Any]] = []

    for summary_file in sorted(base_dir.glob("*/match_summary.json")):
        summary = load_json(summary_file)
        player_entry = find_player_in_summary(summary, normalized_target)
        if player_entry is None:
            continue

        match_dir = summary_file.parent
        player_stats = collect_player_round_stats(match_dir, normalized_target)
        results.append(
            {
                "match_id": summary.get("match_id", match_dir.name),
                "match_date": summary.get("match_date"),
                "game_start": summary.get("game_start"),
                "map_name": extract_map_name(summary.get("map")),
                "agent": player_entry.get("agent"),
                "team": find_player_team(summary, normalized_target),
                "match_kda": extract_player_match_kda(player_entry, player_stats),
                "player": player_entry,
                "score_total": sum(item["score"] for item in player_stats),
                "round_scores": [item["score"] for item in player_stats],
                "rounds_found": len(player_stats),
                "round_details": player_stats,
                "match_dir": str(match_dir.resolve()),
            }
        )

    results.sort(key=lambda item: (item.get("game_start") or "", item["match_id"]), reverse=True)
    return results


def find_player_in_summary(summary: dict[str, Any], normalized_target: str) -> dict[str, Any] | None:
    team_compositions = summary.get("team_compositions", {})
    if not isinstance(team_compositions, dict):
        return None

    for players in team_compositions.values():
        if not isinstance(players, list):
            continue
        for player in players:
            if not isinstance(player, dict):
                continue
            riot_id = normalize_riot_id(str(player.get("riot_id") or ""))
            if riot_id == normalized_target:
                return player

    return None


def find_player_team(summary: dict[str, Any], normalized_target: str) -> str | None:
    team_compositions = summary.get("team_compositions", {})
    if not isinstance(team_compositions, dict):
        return None

    for team_name, players in team_compositions.items():
        if not isinstance(players, list):
            continue
        for player in players:
            if not isinstance(player, dict):
                continue
            riot_id = normalize_riot_id(str(player.get("riot_id") or ""))
            if riot_id == normalized_target:
                return str(team_name)

    return None


def extract_player_match_kda(player_entry: dict[str, Any], round_stats: list[dict[str, Any]]) -> dict[str, int | None]:
    stats = player_entry.get("match_stats")
    if not isinstance(stats, dict):
        return {
            "kills": sum(int(item.get("kills", 0) or 0) for item in round_stats),
            "deaths": None,
            "assists": None,
        }

    return {
        "kills": int(stats.get("kills", 0) or 0),
        "deaths": int(stats.get("deaths", 0) or 0) if stats.get("deaths") is not None else None,
        "assists": int(stats.get("assists", 0) or 0) if stats.get("assists") is not None else None,
    }


def collect_player_round_stats(match_dir: Path, normalized_target: str) -> list[dict[str, Any]]:
    round_stats: list[dict[str, Any]] = []

    for player_file in sorted(match_dir.glob("rounds/round_*/players/*.json")):
        payload = load_json(player_file)
        player = payload.get("player")
        if not isinstance(player, dict):
            continue

        riot_id = build_riot_id(player)
        if normalize_riot_id(riot_id) != normalized_target:
            continue

        stats = payload.get("stats") if isinstance(payload.get("stats"), dict) else {}
        round_stats.append(
            {
                "round_index": int(payload.get("round_index", 0) or 0),
                "score": int(stats.get("score", 0) or 0),
                "kills": int(stats.get("kills", 0) or 0),
                "headshots": int(stats.get("headshots", 0) or 0),
                "bodyshots": int(stats.get("bodyshots", 0) or 0),
                "legshots": int(stats.get("legshots", 0) or 0),
                "round_result": payload.get("round_result"),
                "winning_team": payload.get("winning_team"),
            }
        )

    round_stats.sort(key=lambda item: item["round_index"])
    return round_stats


def build_riot_id(player: dict[str, Any]) -> str:
    name = str(player.get("name") or "").strip()
    tag = str(player.get("tag") or "").strip()
    if name and tag:
        return f"{name}#{tag}"
    return name


def extract_map_name(map_value: Any) -> str | None:
    if isinstance(map_value, dict):
        return str(map_value.get("name") or map_value.get("id") or "")
    if isinstance(map_value, str):
        return map_value
    return None


def format_results(riot_id: str, matches: list[dict[str, Any]]) -> str:
    if not matches:
        return f"Aucun match trouve pour {riot_id}."

    total_score = sum(match["score_total"] for match in matches)
    total_kills = sum(match["match_kda"]["kills"] for match in matches)
    deaths_known = all(match["match_kda"]["deaths"] is not None for match in matches)
    assists_known = all(match["match_kda"]["assists"] is not None for match in matches)
    total_deaths = (
        sum(int(match["match_kda"]["deaths"] or 0) for match in matches)
        if deaths_known
        else None
    )
    total_assists = (
        sum(int(match["match_kda"]["assists"] or 0) for match in matches)
        if assists_known
        else None
    )
    match_dates = [match.get("match_date") for match in matches if match.get("match_date")]
    first_match_date = min(match_dates) if match_dates else "inconnue"
    agent_counter = Counter(
        match.get("agent") for match in matches if match.get("agent")
    )
    agent_history = ", ".join(
        f"{agent}: {count}" for agent, count in agent_counter.most_common()
    ) or "aucun"

    lines = [
        f"Joueur: {riot_id}",
        f"Matchs trouves: {len(matches)}",
        f"Date du premier match: {first_match_date}",
        f"Score total cumule: {total_score}",
        (
            f"K / D / A cumules: {total_kills} / {total_deaths} / {total_assists}"
            if deaths_known and assists_known
            else f"K / D / A cumules: {total_kills} / ? / ?"
        ),
        f"Historique des personnages: {agent_history}",
        "",
    ]

    if not deaths_known or not assists_known:
        lines.append(
            "Note: les deaths/assists ne sont pas presentes dans ce matches_output. "
            "Regenerer les dossiers avec la derniere version de split_valorant_matches.py."
        )
        lines.append("")

    for match in matches:
        lines.append(f"Match ID: {match['match_id']}")
        lines.append(f"Date: {match.get('match_date') or 'inconnue'}")
        lines.append(f"Map: {match.get('map_name') or 'inconnue'}")
        lines.append(f"Equipe: {match.get('team') or 'inconnue'}")
        lines.append(f"Agent: {match.get('agent') or 'inconnu'}")
        lines.append(
            "K / D / A: "
            f"{match['match_kda']['kills']} / "
            f"{match['match_kda']['deaths'] if match['match_kda']['deaths'] is not None else '?'} / "
            f"{match['match_kda']['assists'] if match['match_kda']['assists'] is not None else '?'}"
        )
        lines.append(f"Score total: {match['score_total']}")
        lines.append(f"Scores par round: {', '.join(str(score) for score in match['round_scores']) or 'aucun'}")
        lines.append(f"Dossier: {match['match_dir']}")
        lines.append("Details rounds:")

        for round_item in match["round_details"]:
            lines.append(
                "  "
                f"R{round_item['round_index']:02d} | "
                f"score={round_item['score']} kills={round_item['kills']} "
                f"hs={round_item['headshots']} bs={round_item['bodyshots']} ls={round_item['legshots']} "
                f"result={round_item.get('round_result')}"
            )

        lines.append("")

    return "\n".join(lines).strip()


class PlayerLookupApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Valorant Match Lookup")
        self.root.geometry("980x720")

        self.matches_dir_var = tk.StringVar(value=str(Path("matches_output").resolve()))
        self.player_var = tk.StringVar()

        self._build_ui()

    def _build_ui(self) -> None:
        container = tk.Frame(self.root, padx=12, pady=12)
        container.pack(fill="both", expand=True)

        tk.Label(container, text="Pseudo#tag").grid(row=0, column=0, sticky="w")
        player_entry = tk.Entry(container, textvariable=self.player_var, width=40)
        player_entry.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        player_entry.bind("<Return>", lambda _event: self.run_search())

        tk.Label(container, text="Dossier matches_output").grid(row=0, column=1, sticky="w")
        dir_entry = tk.Entry(container, textvariable=self.matches_dir_var, width=70)
        dir_entry.grid(row=1, column=1, sticky="ew", padx=(0, 8))

        browse_button = tk.Button(container, text="Parcourir", command=self.pick_directory)
        browse_button.grid(row=1, column=2, sticky="ew")

        search_button = tk.Button(container, text="Rechercher", command=self.run_search)
        search_button.grid(row=1, column=3, sticky="ew", padx=(8, 0))

        self.result_text = ScrolledText(container, wrap="word", font=("Consolas", 10))
        self.result_text.grid(row=2, column=0, columnspan=4, sticky="nsew", pady=(12, 0))

        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=3)
        container.columnconfigure(2, weight=0)
        container.columnconfigure(3, weight=0)
        container.rowconfigure(2, weight=1)

    def pick_directory(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.matches_dir_var.get() or ".")
        if selected:
            self.matches_dir_var.set(selected)

    def run_search(self) -> None:
        riot_id = self.player_var.get().strip()
        matches_dir = Path(self.matches_dir_var.get().strip())

        if not riot_id:
            messagebox.showwarning("Champ manquant", "Entre un pseudo au format pseudo#tag.")
            return

        try:
            matches = find_player_matches(matches_dir, riot_id)
        except Exception as exc:
            messagebox.showerror("Erreur", str(exc))
            return

        self.result_text.delete("1.0", tk.END)
        self.result_text.insert(tk.END, format_results(riot_id, matches))


def main() -> None:
    root = tk.Tk()
    app = PlayerLookupApp(root)
    app.result_text.insert(
        tk.END,
        "Entre un joueur au format pseudo#tag, par exemple Lox#728, puis clique sur Rechercher.",
    )
    root.mainloop()


if __name__ == "__main__":
    main()
