"""
Étape : export des tables SQLite vers CSV pour Power BI.

Entrée  : data/portnet.db
Sortie  : data/powerbi_export/*.csv

IMPORTANT : le schéma exporté (noms et ordre des colonnes) est figé dans
portnet_config.EXPORT_COLUMNS. Les requêtes Power Query du rapport utilisent
"Columns = N" : ajouter ou réordonner des colonnes ici fausserait le chargement.
Les colonnes supplémentaires (SLA, variables ML) restent dans la base SQLite.
"""

import os
import sqlite3
import pandas as pd

from portnet_config import EXPORT_COLUMNS

DB_PATH = "data/portnet.db"
EXPORT_DIR = "data/powerbi_export"
ENTIERS_NULLABLES = ["id_temps_traitement", "delai_traitement_jours"]

os.makedirs(EXPORT_DIR, exist_ok=True)
conn = sqlite3.connect(DB_PATH)

for table, colonnes in EXPORT_COLUMNS.items():
    df = pd.read_sql(f"SELECT {', '.join(colonnes)} FROM {table}", conn)
    for c in ENTIERS_NULLABLES:
        if c in df.columns:
            df[c] = df[c].astype("Int64")          # évite "330.0" : entiers propres, vides si NULL
    chemin = f"{EXPORT_DIR}/{table}.csv"
    df.to_csv(chemin, index=False)
    print(f"Exporté : {chemin} ({len(df)} lignes, {len(colonnes)} colonnes)")

conn.close()
print("\nExport terminé. Dans Power BI : Accueil -> Actualiser.")