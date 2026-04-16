#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import time
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import messagebox
from tkinter.scrolledtext import ScrolledText
from typing import Any
from urllib import error, parse, request


API_BASE_URL = "https://api.henrikdev.xyz"
DEFAULT_REGION = "eu"
DEFAULT_PLATFORM = "pc"
PAGE_SIZE = 10


def load_env(file_path: Path) -> dict[str, str]:
    if not file_path.is_file():
        return {}

    values: dict[str, str] = {}
    for raw_line in file_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def sanitize_name(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    clean = clean.strip("._")
    return clean or "unknown"


def parse_since_date(value: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError("La date doit etre au format YYYY-MM-DD.") from exc


def parse_ids(multiline_text: str) -> list[str]:
    ids = []
    for raw_line in multiline_text.splitlines():
        line = raw_line.strip()
        if line:
            ids.append(line)
    return ids


def extract_match_date(match: dict[str, Any]) -> date | None:
    metadata = match.get("metadata")
    if not isinstance(metadata, dict):
        return None

    raw_value = metadata.get("started_at")
    if not isinstance(raw_value, str) or len(raw_value) < 10:
        return None

    try:
        return date.fromisoformat(raw_value[:10])
    except ValueError:
        return None


def fetch_json(url: str, api_key: str | None) -> tuple[int, dict[str, str], Any]:
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = api_key

    req = request.Request(url, headers=headers, method="GET")
    try:
        with request.urlopen(req, timeout=60) as response:
            body = response.read().decode("utf-8")
            return response.status, dict(response.headers.items()), json.loads(body)
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        payload: Any
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = {"error": body}
        return exc.code, dict(exc.headers.items()), payload


def fetch_matches_for_puuid(
    puuid: str,
    since_date: date,
    region: str,
    platform: str,
    api_key: str | None,
    log_callback,
) -> dict[str, Any]:
    matches: list[dict[str, Any]] = []
    seen_match_ids: set[str] = set()
    start = 0
    pages = 0
    reached_older_match = False

    while True:
        query = parse.urlencode({"size": PAGE_SIZE, "start": start})
        url = f"{API_BASE_URL}/valorant/v4/by-puuid/matches/{region}/{platform}/{puuid}?{query}"
        log_callback(f"[{puuid}] Recuperation page start={start}...")

        status, headers, payload = fetch_json(url, api_key)
        pages += 1

        if status == 429:
            retry_after = headers.get("x-ratelimit-reset") or headers.get("Retry-After") or "60"
            wait_seconds = max(int(float(retry_after)), 1)
            log_callback(f"[{puuid}] Rate limit atteinte, attente {wait_seconds}s avant reprise.")
            time.sleep(wait_seconds)
            pages -= 1
            continue

        if status != 200:
            raise RuntimeError(f"API {status} pour {puuid}: {payload}")

        if not isinstance(payload, dict):
            raise RuntimeError(f"Reponse invalide pour {puuid}.")

        page_matches = payload.get("data")
        if not isinstance(page_matches, list) or not page_matches:
            break

        for match in page_matches:
            if not isinstance(match, dict):
                continue

            match_date = extract_match_date(match)
            if match_date is not None and match_date < since_date:
                reached_older_match = True
                continue

            metadata = match.get("metadata") if isinstance(match.get("metadata"), dict) else {}
            match_id = str(metadata.get("match_id") or "")
            if match_id and match_id in seen_match_ids:
                continue

            if match_id:
                seen_match_ids.add(match_id)
            matches.append(match)

        if reached_older_match:
            break

        if len(page_matches) < PAGE_SIZE:
            break

        start += PAGE_SIZE

    log_callback(f"[{puuid}] {len(matches)} match(s) conserves sur {pages} page(s).")
    return {
        "status": 200,
        "data": matches,
    }


def write_output_file(output_dir: Path, puuid: str, payload: dict[str, Any]) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"{sanitize_name(puuid)}.json"
    wrapper = {
        "status": 200,
        "body": payload,
    }
    target.write_text(json.dumps(wrapper, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


class FetchMatchesApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Valorant Match Fetcher")
        self.root.geometry("980x760")

        env = load_env(Path(".env"))

        self.region_var = tk.StringVar(value=DEFAULT_REGION)
        self.platform_var = tk.StringVar(value=DEFAULT_PLATFORM)
        self.date_var = tk.StringVar(value="2026-03-01")
        self.output_dir_var = tk.StringVar(value=str(Path("json").resolve()))
        self.api_key_var = tk.StringVar(value=env.get("VALO_API_KEY", ""))

        self._build_ui()

    def _build_ui(self) -> None:
        container = tk.Frame(self.root, padx=12, pady=12)
        container.pack(fill="both", expand=True)

        tk.Label(container, text="Date minimum (YYYY-MM-DD)").grid(row=0, column=0, sticky="w")
        tk.Entry(container, textvariable=self.date_var, width=20).grid(row=1, column=0, sticky="ew", padx=(0, 8))

        tk.Label(container, text="Region").grid(row=0, column=1, sticky="w")
        tk.Entry(container, textvariable=self.region_var, width=10).grid(row=1, column=1, sticky="ew", padx=(0, 8))

        tk.Label(container, text="Platform").grid(row=0, column=2, sticky="w")
        tk.Entry(container, textvariable=self.platform_var, width=10).grid(row=1, column=2, sticky="ew", padx=(0, 8))

        tk.Label(container, text="Dossier de sortie").grid(row=0, column=3, sticky="w")
        tk.Entry(container, textvariable=self.output_dir_var, width=45).grid(row=1, column=3, sticky="ew", padx=(0, 8))

        tk.Label(container, text="Cle API (optionnelle)").grid(row=2, column=0, sticky="w", pady=(10, 0))
        tk.Entry(container, textvariable=self.api_key_var, show="*", width=40).grid(
            row=3, column=0, columnspan=2, sticky="ew", padx=(0, 8)
        )

        tk.Button(container, text="Lancer la recuperation", command=self.run_fetch).grid(
            row=3, column=3, sticky="ew", pady=(10, 0)
        )

        tk.Label(container, text="PUUIDs a recuperer (un par ligne)").grid(
            row=4, column=0, columnspan=4, sticky="w", pady=(12, 0)
        )

        self.ids_text = ScrolledText(container, wrap="word", height=10)
        self.ids_text.grid(row=5, column=0, columnspan=4, sticky="nsew")

        tk.Label(container, text="Journal").grid(row=6, column=0, columnspan=4, sticky="w", pady=(12, 0))
        self.log_text = ScrolledText(container, wrap="word")
        self.log_text.grid(row=7, column=0, columnspan=4, sticky="nsew")

        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=0)
        container.columnconfigure(2, weight=0)
        container.columnconfigure(3, weight=2)
        container.rowconfigure(5, weight=1)
        container.rowconfigure(7, weight=2)

        self.ids_text.insert(
            "1.0",
            "c6057bc6-3cdb-5df5-81f5-6cc859ec670d",
        )
        self.log("Colle ici un ou plusieurs PUUIDs, un par ligne.")

    def log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] {message}\n")
        self.log_text.see(tk.END)
        self.root.update_idletasks()

    def run_fetch(self) -> None:
        try:
            since_date = parse_since_date(self.date_var.get())
            puuids = parse_ids(self.ids_text.get("1.0", tk.END))
            output_dir = Path(self.output_dir_var.get().strip())
            region = self.region_var.get().strip() or DEFAULT_REGION
            platform = self.platform_var.get().strip() or DEFAULT_PLATFORM
            api_key = self.api_key_var.get().strip() or None

            if not puuids:
                raise ValueError("Ajoute au moins un PUUID.")

            self.log(f"Demarrage de la recuperation pour {len(puuids)} compte(s) depuis {since_date.isoformat()}.")

            saved_files: list[Path] = []
            total_matches = 0

            for puuid in puuids:
                payload = fetch_matches_for_puuid(
                    puuid=puuid,
                    since_date=since_date,
                    region=region,
                    platform=platform,
                    api_key=api_key,
                    log_callback=self.log,
                )
                output_file = write_output_file(output_dir, puuid, payload)
                saved_files.append(output_file)
                total_matches += len(payload.get("data", []))
                self.log(f"[{puuid}] Ecriture terminee: {output_file}")

            self.log(f"Termine. {total_matches} match(s) sauvegardes dans {output_dir.resolve()}.")
            messagebox.showinfo(
                "Recuperation terminee",
                f"{len(saved_files)} fichier(s) JSON ecrit(s) dans:\n{output_dir.resolve()}",
            )
        except Exception as exc:
            self.log(f"Erreur: {exc}")
            messagebox.showerror("Erreur", str(exc))


def main() -> None:
    root = tk.Tk()
    FetchMatchesApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
