# CVAT Dashboard

Interface Streamlit pour piloter les projets d'annotation [CVAT](https://app.cvat.ai) via son API REST.

## Fonctionnalités

### Interface Streamlit (`app.py`)
- **Connexion** : formulaire de login (URL CVAT, identifiant, mot de passe)
- **Onglet Projet** : sélection d'un projet, métriques (images totales / annotées / restantes), liste des jobs avec modification du statut inline
- **Onglet Tous les jobs** : vue globale de tous les jobs de l'organisation avec filtre par statut
- **Recherche** : retrouver le job et la tâche correspondante à partir d'un numéro de job
- **Export Excel** : export du tableau courant au format `.xlsx` nommé `{projet}_{date}.xlsx`

### Script d'inspection (`inspect_job.py`)
- Récupère la première frame de chaque job (métadonnées + image)
- Lit les tags CVAT image-level (label `metadata` → latitude, longitude, orientation, timestamp)
- Sortie texte ou JSON

### Script de liste (`list_projects.py`)
- Liste tous les projets d'une organisation en ligne de commande

## Installation

```bash
pip install requests streamlit pandas openpyxl pillow
```

## Configuration

Les credentials peuvent être définis par variables d'environnement :

```bash
export CVAT_URL="https://app.cvat.ai"
export CVAT_USER="votre@email.com"
export CVAT_PASSWORD="motdepasse"
export CVAT_ORG="NomOrganisation"   # pour inspect_job.py et list_projects.py
```

Sans variables d'environnement, l'interface Streamlit affiche un formulaire de connexion au démarrage.

## Utilisation

### Interface web

```bash
streamlit run app.py
```

Ouvre http://localhost:8501

### Script d'inspection

```bash
# Un seul job
python inspect_job.py --job 3919463

# Tous les jobs d'un projet
python inspect_job.py --project 392646

# Avec sauvegarde des thumbnails dans ./thumbnails/
python inspect_job.py --project 392646 --save-images

# Sortie JSON
python inspect_job.py --project 392646 --json > jobs_meta.json
```

### Liste des projets

```bash
python list_projects.py
```

## Structure des données CVAT

| Endpoint | Usage |
|----------|-------|
| `POST /api/auth/login` | Authentification → token |
| `GET /api/organizations` | Liste des organisations |
| `GET /api/projects?org={slug}` | Projets d'une organisation |
| `GET /api/jobs?project_id={id}&org={slug}` | Jobs d'un projet |
| `GET /api/jobs/{id}/data/meta` | Métadonnées des frames |
| `GET /api/jobs/{id}/data?type=frame&number={n}` | Image d'une frame |
| `GET /api/jobs/{id}/annotations` | Annotations (shapes + tags) |
| `GET /api/labels?job_id={id}` | Labels et specs d'attributs |
| `PATCH /api/jobs/{id}` | Mise à jour du statut |

### Mapping statut → PATCH payload

| Statut affiché | `stage` | `state` |
|----------------|---------|---------|
| `annotation`   | `annotation` | `new` |
| `validation`   | `validation` | — |
| `completed`    | `acceptance` | `completed` |

## Notes

- Les EXIF sont supprimés par CVAT à l'ingestion. Les coordonnées GPS sont stockées dans des tags image-level (label `metadata` avec attributs `latitude`, `longitude`, `orientation`, `time`).
- Le paramètre `number` dans l'API image est le numéro de frame **absolu** dans la tâche (= `start_frame` du job), pas un index relatif.
- La pagination est gérée automatiquement via le champ `next` des réponses.
