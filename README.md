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
- `ml_match_analysis.py` : analyse simple des profils de joueurs avec clustering
- `plot_match_analysis.py` : genere des graphes PNG a partir du rapport ML
- `analyze_agent_regions.py` : analyse les performances contre les regions d'origine lore des agents ennemis
- `ml_region_profiles.py` : clusterise les joueurs selon leurs performances contre les regions d'agents ennemis
- `analyze_agent_genders.py` : analyse les performances contre le genre lore des agents ennemis
- `ml_gender_profiles.py` : clusterise les joueurs selon leurs performances contre ces genres lore
- `analyze_kills_by_agent.py` : analyse quels agents sont le plus tues par quels joueurs
- `analyze_agent_impact.py` : mesure l'impact contre un agent via degats, kills, assists et part des degats d'equipe
- `view_player_vs_agent.py` : interface simple pour consulter un joueur contre un agent
- `analyze_weapon_drops.py` : infere des dons/receptions probables d'armes via une heuristique economique
- `plot_player_vs_agents.py` : genere un graphe PNG des performances d'un joueur contre les agents
- `analyze_weapon_stats.py` : analyse les armes (usage, kills, degats estimes, efficacite)
- `analyze_friendly_fire.py` : analyse le friendly fire entrant/sortant par joueur
- `plot_shot_zone_heatmap.py` : heatmap joueur x head/body/leg
- `ml_shot_zone_profiles.py` : clustering des joueurs selon leurs zones de tir
- `analyze_player_stability.py` : variance, CV et tendances recentes des joueurs
- `analyze_duo_trio_synergies.py` : synergies duo/trio avec IC, taille d'effet et correction BH
- `plot_profile_projection.py` : projection PCA 2D des profils de joueurs
- `data_science_glossary.md` : glossaire des metriques et notions statistiques
- `script_hub.py` : hub pour retrouver et lancer les scripts principaux
- `analyze_player_agent_matchups.py` : analyse un joueur en tant qu'agent, contre les agents ennemis et round par round
- `view_player_agent_vs_agent.py` : interface pour consulter joueur + agent joué vs agent ennemi
- `plot_player_agent_matchups_heatmap.py` : heatmap joueur+agent joué vs agent ennemi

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

## Hub des scripts

Si tu veux un point d'entree unique pour retrouver les scripts Python du projet:

```bash
python3 script_hub.py
```

Le hub regroupe les scripts par categories et permet de lancer leurs commandes par defaut:

- collecte
- exploration
- rapports
- ML
- graphes

Tu as aussi un glossaire des notions statistiques ici:

- `data_science_glossary.md`

## Premiere analyse ML

Tu peux lancer une premiere analyse des profils de joueurs a partir de `matches_output`:

```bash
python3 ml_match_analysis.py
```

Le script:

- extrait des features par joueur et par match
- calcule des moyennes de performance et de style de jeu
- applique un clustering simple pour regrouper les profils proches
- produit un rapport JSON et un rapport texte

Fichiers generes par defaut:

- `analysis_report.json`
- `analysis_report.txt`

## Visualiser les resultats

Tu peux generer des graphes a partir du rapport ML:

```bash
python3 plot_match_analysis.py
```

Le script genere par defaut:

- `plots/players_scatter.png`
- `plots/teammates_network.png`

## Notebook pandas / seaborn

Tu peux aussi explorer les rapports dans un notebook Jupyter avec:

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-analytics.txt
jupyter lab
```

Point de depart fourni:

- `analysis_notebook.ipynb`

Il charge les rapports JSON en `DataFrame` `pandas` et propose plusieurs vues / graphes `seaborn`.

## Analyser les regions d'origine des agents

Tu peux analyser les performances contre des regions du monde basees sur l'origine lore des agents ennemis:

```bash
python3 analyze_agent_regions.py
```

Le script genere:

- `agent_regions_report.json`
- `agent_regions_report.txt`

Il calcule notamment:

- les performances globales contre la region dominante de la composition ennemie
- les performances quand au moins un agent ennemi vient d'une region donnee
- le detail par joueur

## Analyser le genre lore des agents

Tu peux aussi regarder les performances contre les genres lore des agents ennemis:

```bash
python3 analyze_agent_genders.py
python3 ml_gender_profiles.py
```

Le premier script genere:

- `agent_genders_report.json`
- `agent_genders_report.txt`

Le second genere:

- `gender_profile_clusters.json`
- `gender_profile_clusters.txt`

## Clusteriser les profils regionaux

Tu peux aussi regrouper les joueurs selon leurs performances contre les regions lore des agents ennemis:

```bash
python3 ml_region_profiles.py
```

Le script lit `agent_regions_report.json` et genere:

- `region_profile_clusters.json`
- `region_profile_clusters.txt`

## Voir quels agents sont le plus tues

Tu peux analyser quels joueurs tuent le plus quels agents:

```bash
python3 analyze_kills_by_agent.py
```

Le script lit les fichiers bruts du dossier `json/` et genere:

- `kills_by_agent_report.json`
- `kills_by_agent_report.txt`

## Mesurer l'impact contre un agent

Si tu veux reduire le biais du last-hit, tu peux analyser l'impact contre un agent avec:

```bash
python3 analyze_agent_impact.py
```

Le script genere:

- `agent_impact_report.json`
- `agent_impact_report.txt`

Il calcule notamment:

- `damage_per_round`
- `kills_per_round`
- `assists_per_round`
- `kill_or_assist_per_round`
- `team_damage_share`

## Interface joueur vs agent

Tu peux ouvrir une petite interface pour consulter rapidement un joueur contre un agent:

```bash
python3 view_player_vs_agent.py
```

L'interface lit `agent_impact_report.json`, donc pense a lancer `analyze_agent_impact.py` avant si besoin.

## Tenter d'inferer les dons d'armes

Tu peux essayer une heuristique de dons/receptions probables d'armes:

```bash
python3 analyze_weapon_drops.py
```

Le script genere:

- `weapon_drop_report.json`
- `weapon_drop_report.txt`

Attention:

- ce n'est pas une verite exacte
- c'est une inference probable basee sur `loadout_value`, `remaining` et les armes de la team

## Analyse globale des armes

Tu peux aussi analyser les armes utilisees dans les exports:

```bash
python3 analyze_weapon_stats.py
```

Le script genere:

- `weapon_stats_report.json`
- `weapon_stats_report.txt`

Il donne notamment:

- les armes les plus equipees
- les armes avec le plus de kills
- les armes avec le plus de degats estimes
- les armes les moins efficaces
- les armes les plus efficaces

Important:

- "arme la plus achetee" est ici approximee par l'arme la plus souvent equipee au debut du round
- les degats par arme sont estimes a partir des `damage_events` attribues a l'arme equipee sur ce round

## Friendly fire

Tu peux aussi sortir les stats de friendly fire:

```bash
python3 analyze_friendly_fire.py --min-matches 10
```

Le script genere:

- `friendly_fire_report.json`
- `friendly_fire_report.txt`

Il donne notamment:

- le friendly fire sortant par joueur
- le friendly fire entrant par joueur
- les moyennes par match

## Heatmap des zones de tir

Tu peux generer une heatmap simple `joueur x head/body/leg`:

```bash
python3 plot_shot_zone_heatmap.py --min-matches 10
```

Le script genere:

- `shot_zone_heatmap_report.json`
- `plots/shot_zone_heatmap.png`

## Clusters des zones de tir

Tu peux aussi clusteriser les joueurs selon leur repartition `head/body/leg`:

```bash
python3 ml_shot_zone_profiles.py --min-matches 10
```

Le script genere:

- `shot_zone_clusters.json`
- `shot_zone_clusters.txt`

Il sort des groupes du style:

- precision tete
- centre de masse
- profil jambes
- profil equilibre

## Stabilite des joueurs

Tu peux analyser la stabilite et la variance:

```bash
python3 analyze_player_stability.py --min-matches 10
```

Le script genere:

- `player_stability_report.json`
- `player_stability_report.txt`

Il donne notamment:

- ecart-type du score
- coefficient de variation
- intervalle de confiance du score moyen
- tendance recente sur les 5 derniers matchs
- labels de stabilite

## Synergies duo/trio

Tu peux chercher les combinaisons qui surperforment:

```bash
python3 analyze_duo_trio_synergies.py --min-shared-matches 5 --max-group-size 3
```

Le script genere:

- `synergy_report.json`
- `synergy_report.txt`

Il donne notamment:

- winrate observe
- winrate attendu
- IC de Wilson
- taille d'effet
- p-value
- q-value avec correction Benjamini-Hochberg

## Projection PCA des profils

Tu peux aussi visualiser les profils des joueurs en 2D:

```bash
python3 plot_profile_projection.py --min-matches 10
```

Le script genere:

- `plots/player_profiles_pca.png`

## Graphe joueur vs agents

Tu peux generer un graphe pour voir comment un joueur se comporte contre les agents:

```bash
python3 plot_player_vs_agents.py --player "Lagia#0102"
```

Par defaut, le script lit `agent_impact_report.json` et ecrit:

- `plots/Lagia_0102_vs_agents.png`

## Joueur en tant qu'agent vs agents ennemis

Tu peux analyser les performances d'un joueur quand il joue un agent donne:

```bash
python3 analyze_player_agent_matchups.py
```

Le script genere:

- `player_agent_matchups_report.json`
- `player_agent_matchups_report.txt`

Il donne:

- une vue `joueur + agent joué` contre les agents ennemis
- une vue round par round agrégée pour ce joueur quand il joue cet agent

## Interface joueur + agent joué vs agent ennemi

```bash
python3 view_player_agent_vs_agent.py
```

L'interface lit `player_agent_matchups_report.json`.

## Heatmap joueur + agent joué vs agent ennemi

```bash
python3 plot_player_agent_matchups_heatmap.py
```

Par defaut, le script genere:

- `plots/player_agent_matchups_heatmap.png`
