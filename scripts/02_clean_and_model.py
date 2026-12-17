"""
Étape 2 : transformation du CSV brut en modèle en étoile.

Principes :
  - les identifiants des dimensions sont STABLES d'une exécution à l'autre
    (états par ordre métier, types et bureaux par ordre alphabétique) ;
    ainsi Fait_Operations et les dimensions restent toujours cohérentes
  - les colonnes exportées vers Power BI (voir portnet_config.EXPORT_COLUMNS) restent
    identiques ; les colonnes supplémentaires (SLA, ML) sont conservées dans SQLite

Entrée  : data/operations_raw.csv, data/dim_agents.csv
Sortie  : data/dim_*.csv, data/fait_operations.csv
"""

import pandas as pd

from portnet_config import LIEUX, ORDRE_ETAT, SLA_PAR_TYPE, PORTAIL_PAR_TYPE

# Noms français (indépendants de la langue du système)
MOIS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin",
           "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# -----------------------------------------------------------------
# 1. Chargement
# -----------------------------------------------------------------
df_raw = pd.read_csv("data/operations_raw.csv", parse_dates=["date_creation", "date_traitement"])
df_agents_raw = pd.read_csv("data/dim_agents.csv")
MAINTENANT = pd.Timestamp.now()

# -----------------------------------------------------------------
# 2. Dim_Temps : calendrier continu (tous les jours, même sans opération)
# -----------------------------------------------------------------
debut = df_raw["date_creation"].min().normalize()
fin = max(df_raw["date_creation"].max(), df_raw["date_traitement"].max()).normalize()
calendrier = pd.date_range(debut, fin, freq="D")

dim_temps = pd.DataFrame({"date": calendrier})
dim_temps["id_temps"] = dim_temps.index + 1
dim_temps["jour"] = dim_temps["date"].dt.day
dim_temps["mois"] = dim_temps["date"].dt.month
dim_temps["mois_nom"] = dim_temps["mois"].map(lambda m: MOIS_FR[m - 1])
dim_temps["trimestre"] = dim_temps["date"].dt.quarter
dim_temps["annee"] = dim_temps["date"].dt.year
dim_temps["jour_semaine"] = dim_temps["date"].dt.dayofweek.map(lambda d: JOURS_FR[d])
dim_temps = dim_temps[["id_temps", "date", "jour", "mois", "mois_nom", "trimestre", "annee", "jour_semaine"]]
date_to_id = dict(zip(dim_temps["date"], dim_temps["id_temps"]))

# -----------------------------------------------------------------
# 3. Dim_Bureau (ids stables : ordre alphabétique)
# -----------------------------------------------------------------
dim_bureau = pd.DataFrame({"nom_bureau": sorted(LIEUX)})
dim_bureau.insert(0, "id_bureau", range(1, len(dim_bureau) + 1))
dim_bureau["type_lieu"] = dim_bureau["nom_bureau"].map(lambda b: LIEUX[b][2])
bureau_to_id = dict(zip(dim_bureau["nom_bureau"], dim_bureau["id_bureau"]))

# -----------------------------------------------------------------
# 4. Dim_Agent (+ id_bureau, conservé seulement dans SQLite)
# -----------------------------------------------------------------
dim_agent = df_agents_raw[["id_agent", "nom_agent"]].copy()
dim_agent["id_bureau"] = df_agents_raw["bureau"].map(bureau_to_id)

# -----------------------------------------------------------------
# 5. Dim_TypeOperation (+ seuil SLA, conservé seulement dans SQLite)
# -----------------------------------------------------------------
noms_types = sorted(SLA_PAR_TYPE)
dim_type_operation = pd.DataFrame({
    "id_type_operation": range(1, len(noms_types) + 1),
    "libelle_type_operation": noms_types,
    "portail": [PORTAIL_PAR_TYPE[t] for t in noms_types],
    "sla_cible_jours": [SLA_PAR_TYPE[t] for t in noms_types],
})
type_op_to_id = dict(zip(dim_type_operation["libelle_type_operation"], dim_type_operation["id_type_operation"]))

# -----------------------------------------------------------------
# 5b. Dim_Etat (ids stables par ordre métier : Validé=1 ... En cours=4)
# -----------------------------------------------------------------
dim_etat = pd.DataFrame({"libelle_etat": list(ORDRE_ETAT), "ordre_etat": list(ORDRE_ETAT.values())})
dim_etat = dim_etat.sort_values("ordre_etat").reset_index(drop=True)
dim_etat.insert(0, "id_etat", range(1, len(dim_etat) + 1))
etat_to_id = dict(zip(dim_etat["libelle_etat"], dim_etat["id_etat"]))

# -----------------------------------------------------------------
# 6. Fait_Operations : colonnes Power BI d'abord (même ordre qu'avant), extras ensuite
# -----------------------------------------------------------------
fait = pd.DataFrame()
fait["id_operation"] = df_raw["id_operation"]
fait["id_temps_creation"] = df_raw["date_creation"].dt.normalize().map(date_to_id)
fait["id_temps_traitement"] = df_raw["date_traitement"].dt.normalize().map(date_to_id)
fait["id_agent"] = df_raw["id_agent"]
fait["id_bureau"] = df_raw["bureau"].map(bureau_to_id)
fait["id_type_operation"] = df_raw["type_operation"].map(type_op_to_id)
fait["id_etat"] = df_raw["etat"].map(etat_to_id)
fait["type_operateur"] = df_raw["type_operateur"]
fait["type_entite"] = df_raw["type_entite"]
fait["delai_traitement_jours"] = df_raw["delai_traitement_jours"]
fait["montant_mad"] = df_raw["montant_mad"]
fait["poids_net_kg"] = df_raw["poids_net_kg"]
fait["motif_rejet"] = df_raw["motif_rejet"]

# --- colonnes supplémentaires (SQLite uniquement) ---
fait["nb_pieces_jointes"] = df_raw["nb_pieces_jointes"]
fait["canal_depot"] = df_raw["canal_depot"]
fait["operateur_nouveau"] = df_raw["operateur_nouveau"]
fait["charge_par_agent"] = df_raw["charge_par_agent"]
fait["sla_cible_jours"] = df_raw["type_operation"].map(SLA_PAR_TYPE)
fin_dossier = df_raw["date_traitement"].fillna(MAINTENANT)
fait["age_dossier_jours"] = (fin_dossier - df_raw["date_creation"]).dt.days
# hors SLA : délai réel si traité, âge actuel si encore en cours
duree_reference = df_raw["delai_traitement_jours"].fillna(fait["age_dossier_jours"])
fait["hors_sla"] = (duree_reference > fait["sla_cible_jours"]).astype(int)

for c in ["id_temps_traitement", "delai_traitement_jours"]:
    fait[c] = fait[c].astype("Int64")

# -----------------------------------------------------------------
# 7. Contrôles de cohérence
# -----------------------------------------------------------------
assert fait["id_operation"].is_unique, "id_operation doit être unique"
assert (fait["delai_traitement_jours"].dropna() >= 0).all(), "délai négatif détecté"
assert fait["id_agent"].isin(dim_agent["id_agent"]).all(), "agent orphelin détecté"
assert fait["id_bureau"].isin(dim_bureau["id_bureau"]).all(), "bureau orphelin détecté"
assert fait["id_type_operation"].notna().all(), "type d'opération inconnu"
assert fait["id_etat"].notna().all(), "état inconnu"
assert fait["id_temps_creation"].isin(dim_temps["id_temps"]).all(), "date de création hors calendrier"
assert fait["id_temps_traitement"].dropna().isin(dim_temps["id_temps"]).all(), "date de traitement hors calendrier"
assert (df_raw["date_creation"] <= MAINTENANT).all(), "dossier créé dans le futur"
assert (df_raw["date_traitement"].dropna() <= MAINTENANT).all(), "dossier traité dans le futur"
assert (df_raw["date_traitement"].dropna() >= df_raw.loc[df_raw["date_traitement"].notna(), "date_creation"]).all(), "traité avant création"
# un dossier "en cours" n'a ni date de traitement ni délai ; un autre état en a
en_cours = fait["id_etat"] == etat_to_id["En cours de traitement"]
assert fait.loc[en_cours, "id_temps_traitement"].isna().all(), "dossier en cours avec date de traitement"
assert fait.loc[~en_cours, "id_temps_traitement"].notna().all(), "dossier traité sans date de traitement"
print("Contrôles de cohérence : OK")

# -----------------------------------------------------------------
# 8. Export
# -----------------------------------------------------------------
dim_temps_out = dim_temps.copy()
dim_temps_out["date"] = dim_temps_out["date"].dt.strftime("%Y-%m-%d")
dim_temps_out.to_csv("data/dim_temps.csv", index=False)
dim_agent.to_csv("data/dim_agent.csv", index=False)
dim_bureau.to_csv("data/dim_bureau.csv", index=False)
dim_type_operation.to_csv("data/dim_type_operation.csv", index=False)
dim_etat.to_csv("data/dim_etat.csv", index=False)
fait.to_csv("data/fait_operations.csv", index=False)

print("\nRésumé du modèle en étoile :")
for nom, d in [("Dim_Temps", dim_temps), ("Dim_Agent", dim_agent), ("Dim_Bureau", dim_bureau),
               ("Dim_TypeOperation", dim_type_operation), ("Dim_Etat", dim_etat), ("Fait_Operations", fait)]:
    print(f"  {nom:<18}: {len(d):>6} lignes")
print("\nDim_Etat :"); print(dim_etat.to_string(index=False))