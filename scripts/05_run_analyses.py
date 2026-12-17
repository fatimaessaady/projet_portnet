"""
Étape 4 : exécution des requêtes SQL d'analyse (sql/analyses.sql)
contre la base portnet.db, pour vérifier que chaque KPI se calcule
correctement avant de les recréer dans Power BI.
"""

import sqlite3
import pandas as pd

DB_PATH = "data/portnet.db"
SQL_FILE = "sql/analyses.sql"

conn = sqlite3.connect(DB_PATH)

# -----------------------------------------------------------------
# Lecture du fichier .sql et découpage en requêtes individuelles
# (chaque requête est séparée par un point-virgule)
# -----------------------------------------------------------------

with open(SQL_FILE, "r", encoding="utf-8") as f:
    contenu = f.read()

requetes = [q.strip() for q in contenu.split(";") if q.strip() and not q.strip().startswith("--")]

# On ne garde que les vraies requêtes SELECT (on ignore les blocs de commentaires purs)
requetes = [q for q in requetes if "SELECT" in q.upper()]

print(f"{len(requetes)} requêtes trouvées dans {SQL_FILE}\n")

# -----------------------------------------------------------------
# Exécution de chaque requête + affichage du résultat
# -----------------------------------------------------------------

for i, requete in enumerate(requetes, start=1):
    print(f"{'=' * 70}")
    print(f"Requête {i}")
    print(f"{'=' * 70}")
    try:
        resultat = pd.read_sql(requete, conn)
        print(resultat.to_string(index=False))
    except Exception as e:
        print(f"ERREUR sur cette requête : {e}")
    print()

conn.close()
print("Vérification terminée.")