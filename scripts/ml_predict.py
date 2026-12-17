"""
ML étapes 3 à 5 : modèle final, évaluation, importance des variables,
et scoring du risque de rejet des dossiers "En cours de traitement".

Modèle : régression logistique SANS pondération des classes, pour que les
probabilités soient honnêtes (un dossier à 30 % est rejeté environ 3 fois sur 10).

Sorties :
  - table SQLite  Predictions_Risque
  - data/powerbi_export/Predictions_Risque.csv   (à importer dans Power BI)
  - data/ml_importance.csv, data/ml_calibration.csv   (pour le rapport)

Garde-fou : si le modèle n'est pas meilleur que le hasard sur le test, le script
échoue au lieu de publier des prédictions sans valeur.

Lancer depuis la racine du projet :  python -u scripts/ml_predict.py
"""

import os
import sqlite3
from datetime import date

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml_common import CIBLE, DB_PATH, VARIABLES_CATEGORIELLES, charger_donnees, separer
from ml_train import NUMERIQUES, SEED, evaluer, preparer

AUC_MINIMUM = 0.60        # en dessous : on ne publie pas
PCT_ELEVE = 0.85          # les 15 % de dossiers les plus risqués -> "Élevé"
PCT_MOYEN = 0.60          # les 25 % suivants -> "Moyen", le reste -> "Faible"
EXPORT_DIR = "data/powerbi_export"

LIBELLE_CAT = {"type_operation": "Type", "portail": "Portail", "bureau": "Bureau",
               "type_operateur": "Opérateur", "type_entite": "Entité",
               "canal_depot": "Canal", "jour_semaine": "Jour de dépôt"}
LIBELLE_NUM = {"operateur_nouveau": "Opérateur nouveau", "nb_pieces_jointes": "Nb de pièces jointes",
               "charge_par_agent": "Charge du bureau", "mois": "Période (mois)",
               "montant_log": "Montant", "poids_log": "Poids"}


def construire_modele_final():
    prep = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), VARIABLES_CATEGORIELLES),
        ("num", StandardScaler(), NUMERIQUES),
    ])
    return Pipeline([("prep", prep), ("clf", LogisticRegression(max_iter=1000))])


def dense(m):
    return m.toarray() if hasattr(m, "toarray") else np.asarray(m)


def libelle_facteur(nom_colonne, coef):
    """Transforme 'cat__canal_depot_Mobile' en 'Canal : Mobile', etc."""
    if nom_colonne.startswith("cat__"):
        reste = nom_colonne[5:]
        for col, lib in LIBELLE_CAT.items():
            if reste.startswith(col + "_"):
                return f"{lib} : {reste[len(col) + 1:]}"
        return reste
    col = nom_colonne[5:]
    lib = LIBELLE_NUM.get(col, col)
    if col == "operateur_nouveau":
        return lib
    return f"{lib} : {'élevé' if coef > 0 else 'faible'}"


def main():
    df = charger_donnees()
    traites, en_cours = separer(df)

    # ------------------------------------------------------------------
    # 1. Évaluation honnête : entraîner sur 85 % des plus anciens, tester sur les 15 % récents
    # ------------------------------------------------------------------
    coupure = int(0.85 * len(traites))
    appr, test = traites.iloc[:coupure], traites.iloc[coupure:]
    modele_eval = construire_modele_final().fit(preparer(appr), appr[CIBLE])
    p_test = modele_eval.predict_proba(preparer(test))[:, 1]
    res = evaluer(test[CIBLE], p_test)

    print("=== Évaluation du modèle final sur le TEST (dossiers les plus récents) ===")
    print(f"Taux de rejet réel : {100 * test[CIBLE].mean():.1f} % | "
          f"probabilité moyenne prédite : {100 * p_test.mean():.1f} %")
    for cle, v in res.items():
        print(f"  {cle:<20}: {v:.3f}")

    if res["AUC"] < AUC_MINIMUM:
        raise RuntimeError(f"AUC {res['AUC']:.3f} < {AUC_MINIMUM} : le modèle n'est pas fiable, "
                           "prédictions non publiées.")

    # ------------------------------------------------------------------
    # 2. Calibration : la probabilité annoncée correspond-elle à la réalité ?
    # ------------------------------------------------------------------
    groupe = pd.qcut(pd.Series(p_test).rank(method="first"), 5, labels=False)
    calib = (pd.DataFrame({"groupe": groupe.to_numpy(), "predit": p_test, "reel": test[CIBLE].to_numpy()})
             .groupby("groupe").agg(dossiers=("reel", "size"),
                                    proba_predite_moyenne=("predit", "mean"),
                                    taux_rejet_reel=("reel", "mean")).round(3).reset_index())
    calib["groupe"] = calib["groupe"] + 1      # 1 = dossiers les moins risqués, 5 = les plus risqués
    print("\n=== Calibration (5 groupes de risque croissant) ===")
    print(calib.to_string(index=False))
    calib.to_csv("data/ml_calibration.csv", index=False)

    # ------------------------------------------------------------------
    # 3. Importance des variables (permutation : baisse d'AUC quand on mélange la variable)
    # ------------------------------------------------------------------
    perm = permutation_importance(modele_eval, preparer(test), test[CIBLE], scoring="roc_auc",
                                  n_repeats=10, random_state=SEED)
    importance = (pd.DataFrame({"variable": preparer(test).columns,
                                "baisse_AUC_moyenne": perm.importances_mean,
                                "ecart_type": perm.importances_std})
                  .sort_values("baisse_AUC_moyenne", ascending=False).round(4))
    print("\n=== Importance des variables (baisse d'AUC si la variable est mélangée) ===")
    print(importance.to_string(index=False))
    importance.to_csv("data/ml_importance.csv", index=False)

    # ------------------------------------------------------------------
    # 4. Seuils de risque (calculés sur des scores hors échantillon)
    # ------------------------------------------------------------------
    seuil_eleve, seuil_moyen = np.quantile(p_test, [PCT_ELEVE, PCT_MOYEN])
    print(f"\nSeuils : Élevé >= {seuil_eleve:.3f} | Moyen >= {seuil_moyen:.3f}")

    # ------------------------------------------------------------------
    # 5. Modèle final (tous les dossiers traités) et scoring des dossiers en cours
    # ------------------------------------------------------------------
    final = construire_modele_final().fit(preparer(traites), traites[CIBLE])
    colonnes = ["id_operation", "proba_rejet", "niveau_risque", "ordre_niveau",
                "facteur_principal", "date_scoring"]

    if en_cours.empty:
        resultat = pd.DataFrame(columns=colonnes)
        print("\nAucun dossier en cours à scorer.")
    else:
        X = preparer(en_cours)
        proba = final.predict_proba(X)[:, 1]
        prep, clf = final.named_steps["prep"], final.named_steps["clf"]
        noms = prep.get_feature_names_out()
        coef = clf.coef_[0]
        moyenne = dense(prep.transform(preparer(traites))).mean(axis=0)
        contrib = (dense(prep.transform(X)) - moyenne) * coef     # contribution de chaque variable
        idx = contrib.argmax(axis=1)
        facteurs = [libelle_facteur(noms[i], coef[i]) if contrib[k, i] > 0.05 else "Aucun facteur marquant"
                    for k, i in enumerate(idx)]

        niveau = np.where(proba >= seuil_eleve, "Élevé", np.where(proba >= seuil_moyen, "Moyen", "Faible"))
        resultat = pd.DataFrame({
            "id_operation": en_cours["id_operation"].to_numpy(),
            "proba_rejet": np.round(proba, 4),
            "niveau_risque": niveau,
            "ordre_niveau": pd.Series(niveau).map({"Élevé": 1, "Moyen": 2, "Faible": 3}).to_numpy(),
            "facteur_principal": facteurs,
            "date_scoring": date.today().isoformat(),
        }).sort_values("proba_rejet", ascending=False).reset_index(drop=True)

        print(f"\n=== Scoring de {len(resultat)} dossiers en cours ===")
        print(resultat["niveau_risque"].value_counts().to_string())
        print(f"Rejets attendus parmi les dossiers en cours : {proba.sum():.1f}")
        print("\n5 dossiers les plus à risque :")
        print(resultat.head(5).to_string(index=False))

    # ------------------------------------------------------------------
    # 6. Publication : SQLite + CSV pour Power BI
    # ------------------------------------------------------------------
    conn = sqlite3.connect(DB_PATH)
    resultat.to_sql("Predictions_Risque", conn, index=False, if_exists="replace")
    conn.close()
    os.makedirs(EXPORT_DIR, exist_ok=True)
    resultat.to_csv(f"{EXPORT_DIR}/Predictions_Risque.csv", index=False)
    print(f"\nPublié : table Predictions_Risque et {EXPORT_DIR}/Predictions_Risque.csv")


if __name__ == "__main__":
    main()