#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from tkinter.scrolledtext import ScrolledText


BASE_DIR = Path(__file__).resolve().parent

SCRIPTS = [
    {
        "category": "Collecte",
        "name": "Fetch matchs depuis une date",
        "script": "fetch_matches_since_date.py",
        "args": [],
        "description": "Interface pour recuperer les matchs HenrikDev pour plusieurs PUUIDs vers json/.",
    },
    {
        "category": "Collecte",
        "name": "Split tous les JSON",
        "script": "split_json_folder.py",
        "args": ["--include-raw-round-json"],
        "description": "Parcourt json/ et reconstruit matches_output/ avec les rounds et raw.json.",
    },
    {
        "category": "Exploration",
        "name": "Recherche joueur",
        "script": "player_match_lookup.py",
        "args": [],
        "description": "Interface pour retrouver un joueur et ses matchs dans matches_output/.",
    },
    {
        "category": "Exploration",
        "name": "Joueur vs agent",
        "script": "view_player_vs_agent.py",
        "args": [],
        "description": "Interface pour regarder un joueur contre un agent ennemi.",
    },
    {
        "category": "Exploration",
        "name": "Joueur + agent vs agent ennemi",
        "script": "view_player_agent_vs_agent.py",
        "args": [],
        "description": "Interface flexible: joueur seul, joueur+agent, joueur+agent ennemi, ou les trois.",
    },
    {
        "category": "Rapports",
        "name": "Impact contre agents",
        "script": "analyze_agent_impact.py",
        "args": [],
        "description": "Genere agent_impact_report.json/txt.",
    },
    {
        "category": "Rapports",
        "name": "Player agent matchups",
        "script": "analyze_player_agent_matchups.py",
        "args": [],
        "description": "Genere player_agent_matchups_report.json/txt avec les matchups et le khi-deux.",
    },
    {
        "category": "Rapports",
        "name": "Armes",
        "script": "analyze_weapon_stats.py",
        "args": [],
        "description": "Genere weapon_stats_report.json/txt avec usage, kills, degats estimes et efficacite.",
    },
    {
        "category": "Rapports",
        "name": "Friendly fire",
        "script": "analyze_friendly_fire.py",
        "args": ["--min-matches", "10"],
        "description": "Genere friendly_fire_report.json/txt avec incoming/outgoing par joueur.",
    },
    {
        "category": "Rapports",
        "name": "Kills par agent",
        "script": "analyze_kills_by_agent.py",
        "args": ["--min-matches", "10"],
        "description": "Genere kills_by_agent_report.json/txt.",
    },
    {
        "category": "Rapports",
        "name": "Dons d'armes probables",
        "script": "analyze_weapon_drops.py",
        "args": [],
        "description": "Heuristique de dons et receptions probables d'armes.",
    },
    {
        "category": "Rapports",
        "name": "Stabilite joueurs",
        "script": "analyze_player_stability.py",
        "args": ["--min-matches", "10"],
        "description": "Mesure la variance, le CV et les tendances recentes des joueurs.",
    },
    {
        "category": "Rapports",
        "name": "Synergies duo/trio",
        "script": "analyze_duo_trio_synergies.py",
        "args": ["--min-shared-matches", "5", "--max-group-size", "3"],
        "description": "Analyse duos et trios avec IC, taille d'effet et correction BH.",
    },
    {
        "category": "ML",
        "name": "Clusters joueurs",
        "script": "ml_match_analysis.py",
        "args": [],
        "description": "Genere analysis_report.json/txt avec clustering des profils.",
    },
    {
        "category": "ML",
        "name": "Clusters regions",
        "script": "ml_region_profiles.py",
        "args": [],
        "description": "Clusters par performances contre les regions lore.",
    },
    {
        "category": "ML",
        "name": "Clusters genres",
        "script": "ml_gender_profiles.py",
        "args": [],
        "description": "Clusters par performances contre les genres lore des agents.",
    },
    {
        "category": "ML",
        "name": "Clusters zones de tir",
        "script": "ml_shot_zone_profiles.py",
        "args": ["--min-matches", "10"],
        "description": "Clusters par repartition head/body/leg.",
    },
    {
        "category": "Graphes",
        "name": "Graphes ML",
        "script": "plot_match_analysis.py",
        "args": [],
        "description": "Genere le scatter des joueurs et le reseau de coequipiers.",
    },
    {
        "category": "Graphes",
        "name": "Heatmap player-agent matchups",
        "script": "plot_player_agent_matchups_heatmap.py",
        "args": [],
        "description": "Genere une heatmap joueur+agent joue vs agent ennemi.",
    },
    {
        "category": "Graphes",
        "name": "Plot joueur vs agents",
        "script": "plot_player_vs_agents.py",
        "args": ["--player", "Lagia#0102"],
        "description": "Exemple de graphe joueur vs agents. La commande par defaut cible Lagia#0102.",
    },
    {
        "category": "Graphes",
        "name": "Heatmap zones de tir",
        "script": "plot_shot_zone_heatmap.py",
        "args": ["--min-matches", "10"],
        "description": "Genere une heatmap joueur x head/body/leg.",
    },
    {
        "category": "Graphes",
        "name": "Projection PCA profils",
        "script": "plot_profile_projection.py",
        "args": ["--min-matches", "10"],
        "description": "Projection 2D des profils de joueurs pour voir les proximités.",
    },
]


class ScriptHubApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("ValoCustomStats Hub")
        self.root.geometry("1200x760")

        self.script_index: list[dict[str, object]] = []
        self.selected_script: dict[str, object] | None = None

        self._build_ui()
        self._populate_scripts()

    def _build_ui(self) -> None:
        container = tk.Frame(self.root, padx=12, pady=12)
        container.pack(fill="both", expand=True)

        tk.Label(container, text="Scripts disponibles").grid(row=0, column=0, sticky="w")
        tk.Label(container, text="Details").grid(row=0, column=1, sticky="w")

        self.script_listbox = tk.Listbox(container, exportselection=False, width=48)
        self.script_listbox.grid(row=1, column=0, sticky="nsew", padx=(0, 12))
        self.script_listbox.bind("<<ListboxSelect>>", self.on_select_script)

        right_panel = tk.Frame(container)
        right_panel.grid(row=1, column=1, sticky="nsew")

        self.description_text = ScrolledText(right_panel, wrap="word", height=12, font=("Consolas", 10))
        self.description_text.grid(row=0, column=0, columnspan=3, sticky="nsew")

        tk.Button(right_panel, text="Lancer", command=self.run_selected_script).grid(row=1, column=0, sticky="ew", pady=(8, 0))
        tk.Button(right_panel, text="Relire README", command=self.load_readme).grid(row=1, column=1, sticky="ew", padx=8, pady=(8, 0))
        tk.Button(right_panel, text="Actualiser", command=self._populate_scripts).grid(row=1, column=2, sticky="ew", pady=(8, 0))

        tk.Label(container, text="Journal").grid(row=2, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.log_text = ScrolledText(container, wrap="word", font=("Consolas", 10))
        self.log_text.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(4, 0))

        container.columnconfigure(0, weight=0)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(1, weight=1)
        container.rowconfigure(3, weight=1)
        right_panel.columnconfigure(0, weight=1)
        right_panel.columnconfigure(1, weight=1)
        right_panel.columnconfigure(2, weight=1)
        right_panel.rowconfigure(0, weight=1)

    def _populate_scripts(self) -> None:
        self.script_listbox.delete(0, tk.END)
        self.script_index.clear()

        current_category = None
        for script_info in SCRIPTS:
            category = str(script_info["category"])
            if category != current_category:
                current_category = category
                self.script_listbox.insert(tk.END, f"[{category}]")
                self.script_index.append({})

            self.script_listbox.insert(tk.END, f"  {script_info['name']}")
            self.script_index.append(script_info)

        self.description_text.delete("1.0", tk.END)
        self.description_text.insert(
            tk.END,
            "Selectionne un script a gauche pour voir sa commande par defaut et le lancer.",
        )

    def on_select_script(self, _event=None) -> None:
        selection = self.script_listbox.curselection()
        if not selection:
            return

        script_info = self.script_index[selection[0]]
        if not script_info:
            self.selected_script = None
            return

        self.selected_script = script_info
        script = str(script_info["script"])
        args = [str(arg) for arg in script_info.get("args", [])]
        command = [sys.executable, script, *args]

        self.description_text.delete("1.0", tk.END)
        self.description_text.insert(
            tk.END,
            (
                f"Nom: {script_info['name']}\n"
                f"Categorie: {script_info['category']}\n"
                f"Fichier: {script}\n"
                f"Description: {script_info['description']}\n\n"
                f"Commande par defaut:\n{' '.join(command)}"
            ),
        )

    def append_log(self, message: str) -> None:
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)

    def load_readme(self) -> None:
        readme_path = BASE_DIR / "README.md"
        if not readme_path.is_file():
            messagebox.showerror("Erreur", f"README introuvable: {readme_path}")
            return
        self.description_text.delete("1.0", tk.END)
        self.description_text.insert(tk.END, readme_path.read_text(encoding="utf-8"))

    def run_selected_script(self) -> None:
        if not self.selected_script:
            messagebox.showwarning("Selection manquante", "Selectionne un script dans la liste.")
            return

        script = BASE_DIR / str(self.selected_script["script"])
        args = [str(arg) for arg in self.selected_script.get("args", [])]
        command = [sys.executable, str(script), *args]
        self.append_log(f"> {' '.join(command)}")

        def worker() -> None:
            try:
                process = subprocess.run(
                    command,
                    cwd=BASE_DIR,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                output = process.stdout.strip()
                error_output = process.stderr.strip()
                if output:
                    self.root.after(0, lambda: self.append_log(output))
                if error_output:
                    self.root.after(0, lambda: self.append_log(error_output))
                self.root.after(0, lambda: self.append_log(f"Code retour: {process.returncode}\n"))
            except Exception as exc:
                self.root.after(0, lambda: self.append_log(f"Erreur: {exc}\n"))

        threading.Thread(target=worker, daemon=True).start()


def main() -> None:
    root = tk.Tk()
    ScriptHubApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
