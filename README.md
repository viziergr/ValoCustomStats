# ValoCustomStats

Mini site PHP pour tester des appels personnalises a une API de statistiques Valorant depuis un hebergement LAMP.

## Ce que fait cette version

- affiche une page web simple sous Apache
- envoie les appels API depuis PHP avec `cURL`
- garde la cle API cote serveur
- permet de choisir la methode, l'endpoint, les query params, les headers et le body

## Fichiers utiles

- `index.php` : interface web + traitement du formulaire
- `.env.example` : variables de configuration
- `split_valorant_matches.py` : decoupe un gros export JSON en dossiers par match et fichiers par round
- `split_json_folder.py` : parcourt un dossier de JSON et lance le decoupage sur tous les fichiers
- `fetch_matches_since_date.py` : interface pour recuperer les matchs de plusieurs PUUIDs a partir d'une date

## Installation sur Debian 12

```bash
sudo apt update
sudo apt install -y apache2 php libapache2-mod-php php-curl
```

Ensuite:

1. Copier le projet dans `/var/www/html/ValoCustomStats` ou dans un vhost Apache.
2. Copier `.env.example` vers `.env`.
3. Renseigner `VALO_API_BASE_URL`.
4. Ajouter `VALO_API_KEY` si ton fournisseur d'API en demande une.
5. Ouvrir le site dans le navigateur.

## Exemple de config

```env
VALO_API_BASE_URL=https://api.henrikdev.xyz
VALO_API_KEY=
VALO_API_KEY_HEADER=Authorization
```

## Suite logique

- ajouter une authentification basique Apache ou PHP
- ajouter des presets d'endpoints Valorant
- enregistrer un historique des requetes en base MySQL

## Decouper un gros JSON

Si ton export de matchs est trop lourd a lire tel quel, tu peux le decouper avec le script Python:

```bash
python3 split_valorant_matches.py matches.json
```

Sortie par defaut:

- `matches_output/manifest.json`
- `matches_output/<match_id>/match_summary.json`
- `matches_output/<match_id>/rounds/round_01.json`
- `matches_output/<match_id>/rounds/round_02.json`
- `matches_output/<match_id>/rounds/round_01/players/<puuid>.json`

Option utile:

```bash
python3 split_valorant_matches.py matches.json --include-raw-round-json
```

Dans ce mode, chaque round garde aussi une copie brute de son JSON d'origine.

## Traiter tout un dossier json

Si tu mets plusieurs exports dans un dossier `json`, tu peux tous les traiter d'un coup:

```bash
python3 split_json_folder.py --include-raw-round-json
```

Par defaut:

- les fichiers source sont lus dans `json/`
- tous les matchs sont ecrits directement dans `matches_output/`

Exemple:

- `json/output1.json` -> `matches_output/<match_id>/...`
- `json/output2.json` -> `matches_output/<match_id>/...`

## Recuperer tous les matchs depuis une date

Tu peux aussi telecharger automatiquement les matchs HenrikDev depuis une date minimale:

```bash
python3 fetch_matches_since_date.py
```

L'interface permet de:

- choisir une date de debut, par exemple `2026-03-01`
- coller plusieurs `PUUIDs`, un par ligne
- choisir le dossier de sortie, par defaut `json/`
- ecrire un fichier JSON par compte, compatible avec les scripts de split
