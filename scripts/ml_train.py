"""
ML étape 2 : comparer des modèles de prédiction du risque de rejet.

Méthode :
  - découpage CHRONOLOGIQUE : 70 % les plus anciens = entraînement,
    15 % suivants = validation (choix du modèle), 15 % les plus récents = test final
  - 4 modèles : référence (taux moyen), régression logistique, forêt aléatoire,
    gradient boosting
  - métriques adaptées au déséquilibre (≈ 12 % de rejets) : AUC, PR-AUC, et
    précision / rappel / lift parmi les 15 % de dossiers jugés les plus risqués
    (un superviseur ne peut contrôler qu'une petite part des dossiers)

Lancer depuis la racine du projet :  python -u scripts/ml_train.py
"""

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml_common import CIBLE, VARIABLES_CATEGORIELLES, charger_donnees, separer

NUMERIQUES = ["operateur_nouveau", "nb_pieces_jointes", "charge_par_agent",
              "mois", "montant_log", "poids_log"]
SEED = 42
TAUX_ALERTE = 0.15      # part des dossiers signalés comme "à risque"


def preparer(df):
    """Construit la matrice de variables. Montant / poids vides = "non applicable" -> 0."""
    X = df[VARIABLES_CATEGORIELLES].copy()
    for c in ["operateur_nouveau", "nb_pieces_jointes", "charge_par_agent", "mois"]:
        X[c] = df[c]
    X["montant_log"] = np.log1p(df["montant_mad"].fillna(0))
    X["poids_log"] = np.log1p(df["poids_net_kg"].fillna(0))
    return X


def construire_modele(nom):
    prep = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), VARIABLES_CATEGORIELLES),
        ("num", StandardScaler(), NUMERIQUES),
    ])
    if nom == "Référence (taux moyen)":
        clf = DummyClassifier(strategy="prior")
    elif nom == "Régression logistique":
        clf = LogisticRegression(max_iter=1000, C=1.0, class_weight="balanced")
    elif nom == "Forêt aléatoire":
        clf = RandomForestClassifier(n_estimators=300, min_samples_leaf=20,
                                     class_weight="balanced_subsample",
                                     random_state=SEED, n_jobs=-1)
    elif nom == "Gradient boosting":
        clf = GradientBoostingClassifier(n_estimators=150, max_depth=3,
                                         learning_rate=0.05, random_state=SEED)
    else:
        raise ValueError(nom)
    return Pipeline([("prep", prep), ("clf", clf)])


NOMS_MODELES = ["Référence (taux moyen)", "Régression logistique", "Forêt aléatoire", "Gradient boosting"]


def evaluer(y, proba, taux=TAUX_ALERTE):
    y = np.asarray(y)
    k = max(1, int(round(taux * len(y))))
    # bruit infime : départage au hasard les scores identiques (ex. modèle de référence)
    proba = np.asarray(proba) + np.random.default_rng(SEED).random(len(y)) * 1e-9
    top = np.argsort(-proba)[:k]
    precision = y[top].mean()
    return {
        "AUC": roc_auc_score(y, proba),
        "PR-AUC": average_precision_score(y, proba),
        f"précision top {int(taux * 100)} %": precision,
        f"rappel top {int(taux * 100)} %": y[top].sum() / y.sum(),
        "lift": precision / y.mean(),
    }


def main():
    df = charger_donnees()
    traites, _ = separer(df)
    n = len(traites)
    i1, i2 = int(0.70 * n), int(0.85 * n)
    train, val, test = traites.iloc[:i1], traites.iloc[i1:i2], traites.iloc[i2:]

    print("Découpage chronologique :")
    for nom, d in [("entraînement", train), ("validation", val), ("test", test)]:
        print(f"  {nom:<13}: {len(d):>5} dossiers | {d['date_creation'].min().date()} -> "
              f"{d['date_creation'].max().date()} | rejet {round(100 * d[CIBLE].mean(), 1)} %")

    lignes, scores = [], {}
    for nom in NOMS_MODELES:
        modele = construire_modele(nom)
        modele.fit(preparer(train), train[CIBLE])
        proba = modele.predict_proba(preparer(val))[:, 1]
        scores[nom] = proba
        lignes.append({"modèle": nom, **evaluer(val[CIBLE], proba)})

    tableau = pd.DataFrame(lignes)
    print("\n=== Comparaison sur la VALIDATION ===")
    print(tableau.round(3).to_string(index=False))
    tableau.round(4).to_csv("data/ml_comparaison.csv", index=False)

    meilleur = tableau.drop(0).sort_values("PR-AUC", ascending=False).iloc[0]["modèle"]
    print(f"\nMeilleur modèle (PR-AUC sur la validation) : {meilleur}")

    # évaluation finale : on réentraîne sur entraînement + validation, on teste UNE fois
    final = construire_modele(meilleur)
    appr = pd.concat([train, val])
    final.fit(preparer(appr), appr[CIBLE])
    res = evaluer(test[CIBLE], final.predict_proba(preparer(test))[:, 1])
    ref = evaluer(test[CIBLE], construire_modele(NOMS_MODELES[0]).fit(
        preparer(appr), appr[CIBLE]).predict_proba(preparer(test))[:, 1])

    print("\n=== Évaluation finale sur le TEST (dossiers les plus récents) ===")
    print(f"Taux de rejet réel dans le test : {round(100 * test[CIBLE].mean(), 1)} %")
    for cle, val_ in res.items():
        print(f"  {cle:<20}: {val_:.3f}   (référence : {ref[cle]:.3f})")


if __name__ == "__main__":
    main()