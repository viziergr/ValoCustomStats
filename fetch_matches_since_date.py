#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import time
import tkinter as tk
from collections import deque
from datetime import date, datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import messagebox
from tkinter.scrolledtext import ScrolledText
from typing import Any
from urllib import error, parse, request


API_BASE_URL = "https://api.henrikdev.xyz"
DEFAULT_REGION = "eu"
DEFAULT_PLATFORM = "pc"
PAGE_SIZE = 10
MAX_REQUESTS_PER_MINUTE = 20
DEFAULT_PUUID_FILE = Path("puuids.txt")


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


def load_puuids_file(file_path: Path) -> list[str]:
    if not file_path.is_file():
        return []
    return parse_ids(file_path.read_text(encoding="utf-8"))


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


class RateLimiter:
    def __init__(self, max_requests: int, period_seconds: float) -> None:
        self.max_requests = max_requests
        self.period_seconds = period_seconds
        self.request_times: deque[float] = deque()
        self.remote_remaining: int | None = None
        self.remote_reset_seconds: int | None = None

    def wait_for_slot(self, log_callback) -> None:
        if self.remote_remaining is not None and self.remote_reset_seconds is not None:
            if self.remote_remaining <= 0:
                wait_seconds = max(self.remote_reset_seconds, 1)
                log_callback(
                    f"Rate limit API: attente {wait_seconds}s avant la prochaine requete "
                    f"(remaining={self.remote_remaining}, reset={self.remote_reset_seconds}s)."
                )
                time.sleep(wait_seconds)
                self.remote_remaining = None
                self.remote_reset_seconds = None

        now = time.monotonic()
        while self.request_times and now - self.request_times[0] >= self.period_seconds:
            self.request_times.popleft()

        if len(self.request_times) < self.max_requests:
            return

        wait_seconds = self.period_seconds - (now - self.request_times[0])
        wait_seconds = max(wait_seconds, 0.0)
        log_callback(
            f"Limitation volontaire active: attente {wait_seconds:.1f}s pour rester sous {self.max_requests} requetes/min."
        )
        time.sleep(wait_seconds)

        now = time.monotonic()
        while self.request_times and now - self.request_times[0] >= self.period_seconds:
            self.request_times.popleft()

    def mark_request(self) -> None:
        self.request_times.append(time.monotonic())

    def update_from_headers(self, headers: dict[str, str], log_callback) -> None:
        normalized = {key.lower(): value for key, value in headers.items()}

        remaining_value = normalized.get("x-ratelimit-remaining")
        reset_value = normalized.get("x-ratelimit-reset")

        try:
            self.remote_remaining = int(float(remaining_value)) if remaining_value is not None else None
        except ValueError:
            self.remote_remaining = None

        try:
            self.remote_reset_seconds = int(float(reset_value)) if reset_value is not None else None
        except ValueError:
            self.remote_reset_seconds = None

        if self.remote_remaining is not None and self.remote_reset_seconds is not None:
            log_callback(
                f"Headers API: remaining={self.remote_remaining}, reset={self.remote_reset_seconds}s."
            )


def fetch_json(
    url: str,
    api_key: str | None,
    rate_limiter: RateLimiter,
    log_callback,
) -> tuple[int, dict[str, str], Any]:
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = api_key

    rate_limiter.wait_for_slot(log_callback)
    req = request.Request(url, headers=headers, method="GET")
    rate_limiter.mark_request()
    try:
        with request.urlopen(req, timeout=60) as response:
            body = response.read().decode("utf-8")
            response_headers = dict(response.headers.items())
            rate_limiter.update_from_headers(response_headers, log_callback)
            return response.status, response_headers, json.loads(body)
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        response_headers = dict(exc.headers.items())
        rate_limiter.update_from_headers(response_headers, log_callback)
        payload: Any
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = {"error": body}
        return exc.code, response_headers, payload


def fetch_matches_for_puuid(
    puuid: str,
    since_date: date,
    region: str,
    platform: str,
    mode: str | None,
    api_key: str | None,
    rate_limiter: RateLimiter,
    output_dir: Path,
    log_callback,
) -> dict[str, Any]:
    matches: list[dict[str, Any]] = []
    seen_match_ids: set[str] = set()
    start = 0
    pages = 0
    reached_older_match = False

    while True:
        query_params: dict[str, Any] = {"size": PAGE_SIZE, "start": start}
        if mode:
            query_params["mode"] = mode
        query = parse.urlencode(query_params)
        url = f"{API_BASE_URL}/valorant/v4/by-puuid/matches/{region}/{platform}/{puuid}?{query}"
        log_callback(f"[{puuid}] Recuperation page start={start}...")

        status, headers, payload = fetch_json(url, api_key, rate_limiter, log_callback)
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

        partial_payload = {
            "status": 200,
            "data": matches,
        }
        partial_file = write_output_file(output_dir, puuid, partial_payload)
        log_callback(f"[{puuid}] Sauvegarde partielle: {len(matches)} match(s) -> {partial_file}")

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
        self.log_queue: Queue[str] = Queue()
        self.is_running = False

        env = load_env(Path(".env"))

        self.region_var = tk.StringVar(value=DEFAULT_REGION)
        self.platform_var = tk.StringVar(value=DEFAULT_PLATFORM)
        self.date_var = tk.StringVar(value="2026-03-01")
        self.output_dir_var = tk.StringVar(value=str(Path("json").resolve()))
        self.api_key_var = tk.StringVar(value=env.get("VALO_API_KEY", ""))
        self.puuids_file = DEFAULT_PUUID_FILE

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

        button_row = tk.Frame(container)
        button_row.grid(row=3, column=3, sticky="ew", pady=(10, 0))
        button_row.columnconfigure(0, weight=1)
        button_row.columnconfigure(1, weight=1)

        self.fetch_button = tk.Button(button_row, text="Lancer la recuperation", command=self.run_fetch)
        self.fetch_button.grid(row=0, column=0, sticky="ew")

        self.fetch_custom_button = tk.Button(
            button_row,
            text="Recuperer les customs",
            command=self.run_fetch_custom,
        )
        self.fetch_custom_button.grid(row=0, column=1, sticky="ew", padx=(8, 0))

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

        loaded_ids = load_puuids_file(self.puuids_file)
        if loaded_ids:
            self.ids_text.insert("1.0", "\n".join(loaded_ids))
            self.log(f"{len(loaded_ids)} PUUID(s) charges depuis {self.puuids_file.resolve()}.")
        else:
            self.ids_text.insert(
                "1.0",
                "c6057bc6-3cdb-5df5-81f5-6cc859ec670d",
            )
            self.log(
                f"Aucun {self.puuids_file.name} trouve. Colle ici un ou plusieurs PUUIDs, un par ligne."
            )
        self.root.after(200, self.flush_log_queue)

    def log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] {message}\n")
        self.log_text.see(tk.END)

    def log_from_worker(self, message: str) -> None:
        self.log_queue.put(message)

    def flush_log_queue(self) -> None:
        try:
            while True:
                self.log(self.log_queue.get_nowait())
        except Empty:
            pass
        finally:
            self.root.after(200, self.flush_log_queue)

    def run_fetch(self) -> None:
        self._start_fetch(mode=None)

    def run_fetch_custom(self) -> None:
        self._start_fetch(mode="custom")

    def _start_fetch(self, mode: str | None) -> None:
        try:
            if self.is_running:
                raise ValueError("Une recuperation est deja en cours.")

            since_date = parse_since_date(self.date_var.get())
            puuids = parse_ids(self.ids_text.get("1.0", tk.END))
            output_dir = Path(self.output_dir_var.get().strip())
            region = self.region_var.get().strip() or DEFAULT_REGION
            platform = self.platform_var.get().strip() or DEFAULT_PLATFORM
            api_key = self.api_key_var.get().strip() or None

            if not puuids:
                raise ValueError("Ajoute au moins un PUUID.")

            self.is_running = True
            self.fetch_button.config(state="disabled")
            self.fetch_custom_button.config(state="disabled")
            mode_label = mode or "tous modes"
            self.log(
                f"Demarrage de la recuperation pour {len(puuids)} compte(s) depuis {since_date.isoformat()} "
                f"(mode={mode_label})."
            )
            self.log(f"Limite configuree: {MAX_REQUESTS_PER_MINUTE} requetes par minute maximum.")
            self.log(f"Dossier de sortie: {output_dir.resolve()}")
            self.log("L'interface reste active pendant les attentes de rate limit.")

            worker = Thread(
                target=self._run_fetch_worker,
                args=(since_date, puuids, output_dir, region, platform, mode, api_key),
                daemon=True,
            )
            worker.start()
        except Exception as exc:
            self.log(f"Erreur: {exc}")
            messagebox.showerror("Erreur", str(exc))

    def _run_fetch_worker(
        self,
        since_date: date,
        puuids: list[str],
        output_dir: Path,
        region: str,
        platform: str,
        mode: str | None,
        api_key: str | None,
    ) -> None:
        try:
            saved_files: list[Path] = []
            total_matches = 0
            rate_limiter = RateLimiter(MAX_REQUESTS_PER_MINUTE, 60.0)

            for puuid in puuids:
                payload = fetch_matches_for_puuid(
                    puuid=puuid,
                    since_date=since_date,
                    region=region,
                    platform=platform,
                    mode=mode,
                    api_key=api_key,
                    rate_limiter=rate_limiter,
                    output_dir=output_dir,
                    log_callback=self.log_from_worker,
                )
                output_file = write_output_file(output_dir, puuid, payload)
                saved_files.append(output_file)
                total_matches += len(payload.get("data", []))
                self.log_from_worker(f"[{puuid}] Ecriture terminee: {output_file}")

            self.log_from_worker(f"Termine. {total_matches} match(s) sauvegardes dans {output_dir.resolve()}.")
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "Recuperation terminee",
                    f"{len(saved_files)} fichier(s) JSON ecrit(s) dans:\n{output_dir.resolve()}",
                ),
            )
        except Exception as exc:
            self.log_from_worker(f"Erreur: {exc}")
            self.root.after(0, lambda: messagebox.showerror("Erreur", str(exc)))
        finally:
            self.root.after(0, self._finish_run)

    def _finish_run(self) -> None:
        self.is_running = False
        self.fetch_button.config(state="normal")
        self.fetch_custom_button.config(state="normal")


def main() -> None:
    root = tk.Tk()
    FetchMatchesApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
