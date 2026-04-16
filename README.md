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
