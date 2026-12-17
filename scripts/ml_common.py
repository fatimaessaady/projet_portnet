"""
Outils communs pour la partie ML : chargement des données depuis SQLite.

Variables utilisées = uniquement ce qui est connu AU DÉPÔT du dossier.
Exclues volontairement (connues seulement après la décision, donc fuite de données) :
delai_traitement_jours, date_traitement, hors_sla, age_dossier_jours, motif_rejet, id_etat.
"""

import sqlite3
import pandas as pd

DB_PATH = "data/portnet.db"

CIBLE = "rejete"
VARIABLES_CATEGORIELLES = ["type_operation", "portail", "bureau", "type_operateur",
                           "type_entite", "canal_depot", "jour_semaine"]
VARIABLES_NUMERIQUES = ["operateur_nouveau", "nb_pieces_jointes", "montant_mad",
                        "poids_net_kg", "charge_par_agent", "mois"]

REQUETE = """
SELECT f.id_operation,
       t.libelle_type_operation AS type_operation, t.portail,
       b.nom_bureau AS bureau,
       f.type_operateur, f.type_entite, f.canal_depot,
       f.operateur_nouveau, f.nb_pieces_jointes,
       f.montant_mad, f.poids_net_kg, f.charge_par_agent,
       d.date AS date_creation, e.libelle_etat AS etat
FROM Fait_Operations f
JOIN Dim_TypeOperation t ON f.id_type_operation = t.id_type_operation
JOIN Dim_Bureau b ON f.id_bureau = b.id_bureau
JOIN Dim_Etat e ON f.id_etat = e.id_etat
JOIN Dim_Temps d ON f.id_temps_creation = d.id_temps
"""


def charger_donnees():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql(REQUETE, conn)
    conn.close()
    df["date_creation"] = pd.to_datetime(df["date_creation"])
    df["mois"] = df["date_creation"].dt.month
    df["jour_semaine"] = df["date_creation"].dt.day_name()
    df[CIBLE] = (df["etat"] == "Rejeté").astype(int)
    return df.sort_values("date_creation").reset_index(drop=True)


def separer(df):
    """traites = décision finale connue (Validé / Rejeté) ; en_cours = dossiers à scorer."""
    traites = df[df["etat"].isin(["Validé", "Rejeté"])].copy()
    en_cours = df[df["etat"] == "En cours de traitement"].copy()
    return traites, en_cours


if __name__ == "__main__":
    df = charger_donnees()
    traites, en_cours = separer(df)
    print(f"Dossiers au total      : {len(df)}")
    print(f"Pour l'entraînement    : {len(traites)} (Validé ou Rejeté)")
    print(f"À scorer (En cours)    : {len(en_cours)}")
    print(f"Taux de rejet          : {round(100 * traites[CIBLE].mean(), 1)} %")
    print(f"Période d'entraînement : {traites['date_creation'].min().date()} -> {traites['date_creation'].max().date()}")
    print("\nValeurs manquantes par variable (attendu : montant/poids vides pour certains types) :")
    print(traites[VARIABLES_CATEGORIELLES + VARIABLES_NUMERIQUES].isna().sum().to_string())
    print("\nContrôle de cohérence, taux de rejet (%) selon le nombre de pièces jointes :")
    print((traites.groupby("nb_pieces_jointes")[CIBLE].mean() * 100).round(1).to_string())