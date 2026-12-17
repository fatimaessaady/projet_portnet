"""
Étape 3 : chargement des 6 CSV (modèle en étoile) dans une base SQLite.

Entrée  : data/dim_*.csv, data/fait_operations.csv
Sortie  : data/portnet.db
"""

import sqlite3
import pandas as pd
import os

DB_PATH = "data/portnet.db"

# -----------------------------------------------------------------
# 1. Repartir d'une base propre (évite les doublons si on relance)
# -----------------------------------------------------------------

if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
    print(f"Ancienne base supprimée : {DB_PATH}")

conn = sqlite3.connect(DB_PATH)

# -----------------------------------------------------------------
# 2. Chargement des dimensions (pandas -> SQL, simple et rapide)
# -----------------------------------------------------------------

dim_temps = pd.read_csv("data/dim_temps.csv")
dim_agent = pd.read_csv("data/dim_agent.csv")
dim_bureau = pd.read_csv("data/dim_bureau.csv")
dim_type_operation = pd.read_csv("data/dim_type_operation.csv")
dim_etat = pd.read_csv("data/dim_etat.csv")
fait_operations = pd.read_csv("data/fait_operations.csv")

dim_temps.to_sql("Dim_Temps", conn, index=False, if_exists="replace")
dim_agent.to_sql("Dim_Agent", conn, index=False, if_exists="replace")
dim_bureau.to_sql("Dim_Bureau", conn, index=False, if_exists="replace")
dim_type_operation.to_sql("Dim_TypeOperation", conn, index=False, if_exists="replace")
dim_etat.to_sql("Dim_Etat", conn, index=False, if_exists="replace")
fait_operations.to_sql("Fait_Operations", conn, index=False, if_exists="replace")

print("Les 6 tables ont été chargées dans SQLite.")

# -----------------------------------------------------------------
# 3. Ajout des clés primaires (bonnes pratiques)
#    Note : SQLite ne permet pas d'ajouter une clé primaire après
#    coup avec ALTER TABLE -> on la définit via une contrainte
#    UNIQUE, ce qui a le même effet pratique pour nos besoins.
# -----------------------------------------------------------------

cur = conn.cursor()
cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_temps ON Dim_Temps(id_temps)")
cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_agent ON Dim_Agent(id_agent)")
cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_bureau ON Dim_Bureau(id_bureau)")
cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_type_op ON Dim_TypeOperation(id_type_operation)")
cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_etat ON Dim_Etat(id_etat)")
cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_operation ON Fait_Operations(id_operation)")
conn.commit()
print("Index/clés uniques créés sur chaque table.")

# -----------------------------------------------------------------
# 4. Vérification : on compte les lignes de chaque table
# -----------------------------------------------------------------

tables = [
    "Dim_Temps", "Dim_Agent", "Dim_Bureau",
    "Dim_TypeOperation", "Dim_Etat", "Fait_Operations",
]

print("\nVérification du contenu de la base :")
for table in tables:
    count = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"  {table:<20} : {count} lignes")

# -----------------------------------------------------------------
# 5. Petit test : une vraie jointure pour vérifier que les clés
#    entre les tables fonctionnent bien
# -----------------------------------------------------------------

test_query = """
SELECT
    f.id_operation,
    t.date,
    a.nom_agent,
    b.nom_bureau,
    top.libelle_type_operation,
    e.libelle_etat
FROM Fait_Operations f
JOIN Dim_Temps t ON f.id_temps_creation = t.id_temps
JOIN Dim_Agent a ON f.id_agent = a.id_agent
JOIN Dim_Bureau b ON f.id_bureau = b.id_bureau
JOIN Dim_TypeOperation top ON f.id_type_operation = top.id_type_operation
JOIN Dim_Etat e ON f.id_etat = e.id_etat
LIMIT 5;
"""

print("\nTest de jointure entre les tables (5 premières lignes) :")
resultat = pd.read_sql(test_query, conn)
print(resultat)

conn.close()
print(f"\nBase créée avec succès : {DB_PATH}")