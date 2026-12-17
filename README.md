# PortNet – Tableau de bord décisionnel

Projet de stage chez PORTNET S.A (15/08/2026 – 15/10/2026), ENSIAS – Business Intelligence & Analytics.

Pipeline de données automatisé, contrôle des délais (SLA), tableau de bord Power BI et prédiction du risque de rejet des dossiers.

> Les données sont synthétiques (générées par script).

## Technologies

Python, SQLite, SQL, Apache Airflow, Docker, Power BI, scikit-learn

## Structure

- `scripts/` : génération, nettoyage, chargement SQLite, contrôle SLA, export Power BI, modèle ML
- `dags/` : DAG Airflow
- `sql/` : requêtes d'analyse
- `docker-compose.yaml` : environnement Airflow

## Lancer le projet

1. Créer un fichier `.env` avec une clé `FERNET_KEY`
2. `docker compose up -d`
3. Ouvrir http://localhost:8080 et lancer le DAG

## Auteure

Fatima Es-Saady
