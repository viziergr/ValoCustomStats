#!/usr/bin/env python3
"""
Parcourt un dossier de fichiers JSON et lance le decoupage de chacun.

Usage:
    python split_json_folder.py
    python split_json_folder.py --input-dir json --output-dir matches_output
"""

from __future__ import annotations

import argparse
from pathlib import Path

from split_valorant_matches import extract_matches, load_json, process_matches


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Traite tous les fichiers JSON d'un dossier avec split_valorant_matches."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("json"),
        help="Dossier contenant les fichiers JSON a traiter. Par defaut: json",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("matches_output"),
        help="Dossier racine de sortie. Par defaut: matches_output",
    )
    parser.add_argument(
        "--include-raw-round-json",
        action="store_true",
        help="Ajoute aussi un fichier raw.json complet pour chaque round.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if not args.input_dir.is_dir():
        raise SystemExit(f"Dossier introuvable: {args.input_dir}")

    json_files = sorted(args.input_dir.glob("*.json"))
    if not json_files:
        raise SystemExit(f"Aucun fichier JSON trouve dans: {args.input_dir}")

    total_matches = 0
    args.output_dir.mkdir(parents=True, exist_ok=True)

    for json_file in json_files:
        payload = load_json(json_file)
        matches = extract_matches(payload)
        if not matches:
            print(f"{json_file.name}: aucun match trouve, fichier ignore.")
            continue

        process_matches(matches, args.output_dir, args.include_raw_round_json)
        total_matches += len(matches)
        print(f"{json_file.name}: {len(matches)} match(s) traite(s) -> {args.output_dir.resolve()}")

    print(f"Total: {total_matches} match(s) traites dans {len(json_files)} fichier(s).")


if __name__ == "__main__":
    main()
