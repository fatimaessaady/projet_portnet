"""
Contrôle des seuils SLA (délai cible par type d'opération).

Les seuils sont lus dans la base (Dim_TypeOperation.sla_cible_jours, définis dans
portnet_config.py). Un dossier est "hors SLA" si son délai réel (ou, s'il est encore
en cours, son âge actuel) dépasse le seuil de son type.

Des alertes sont émises par type d'opération, par bureau et par agent.
"""

import sqlite3
import pandas as pd

DB_PATH = "data/portnet.db"
SEUIL_TYPE = 15      # % de dossiers hors SLA au-delà duquel un type d'opération est signalé
SEUIL_LIEU = 15      # idem pour un bureau / port
SEUIL_AGENT = 20     # idem pour un agent
SEUIL_RECENT = 15    # idem pour un bureau sur les 30 derniers jours (détecte une dégradation récente)
FENETRE_RECENT = 30  # jours
MIN_DOSSIERS = 30    # on n'alerte pas sur un échantillon trop petit


def resume(df, cle):
    r = (df.groupby(cle)
           .agg(nb_dossiers=("id_operation", "count"), nb_hors_sla=("hors_sla", "sum"))
           .reset_index())
    r["pourcentage_hors_sla"] = (100 * r["nb_hors_sla"] / r["nb_dossiers"]).round(1)
    return r.sort_values("pourcentage_hors_sla", ascending=False)


def afficher_alertes(titre, r, seuil, cle):
    a = r[(r["pourcentage_hors_sla"] > seuil) & (r["nb_dossiers"] >= MIN_DOSSIERS)]
    if a.empty:
        print(f"✅ {titre} : aucune alerte (seuil {seuil} %)")
        return 0
    print(f"⚠️  ALERTE {titre} : {len(a)} élément(s) au-dessus de {seuil} % hors SLA")
    for _, l in a.iterrows():
        print(f"   - {l[cle]} : {l['pourcentage_hors_sla']} % hors SLA "
              f"({int(l['nb_hors_sla'])}/{int(l['nb_dossiers'])} dossiers)")
    return len(a)


def verifier_sla():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql("""
        SELECT f.id_operation, f.hors_sla, f.id_etat,
               t.libelle_type_operation AS type_operation, t.portail,
               b.nom_bureau AS bureau, a.nom_agent AS agent, d.date AS date_creation
        FROM Fait_Operations f
        JOIN Dim_Temps d ON f.id_temps_creation = d.id_temps
        JOIN Dim_TypeOperation t ON f.id_type_operation = t.id_type_operation
        JOIN Dim_Bureau b ON f.id_bureau = b.id_bureau
        JOIN Dim_Agent a ON f.id_agent = a.id_agent
        WHERE f.id_etat <> (SELECT id_etat FROM Dim_Etat WHERE libelle_etat = 'Annulé')
    """, conn)
    conn.close()

    par_type = resume(df, "type_operation")
    par_bureau = resume(df, "bureau")
    par_agent = resume(df, "agent")
    df["date_creation"] = pd.to_datetime(df["date_creation"])
    recent = df[df["date_creation"] >= pd.Timestamp.now().normalize() - pd.Timedelta(days=FENETRE_RECENT)]
    par_bureau_recent = resume(recent, "bureau")

    print("=" * 70)
    print(f"Contrôle SLA : {len(df)} dossiers (hors annulés) | "
          f"{round(100 * df['hors_sla'].mean(), 1)} % hors SLA au global")
    print("=" * 70)
    print("\nPar type d'opération :"); print(par_type.to_string(index=False))
    print("\nPar bureau / port :");    print(par_bureau.to_string(index=False))
    print()

    n = afficher_alertes("types d'opération", par_type, SEUIL_TYPE, "type_operation")
    n += afficher_alertes("bureaux / ports", par_bureau, SEUIL_LIEU, "bureau")
    n += afficher_alertes("agents", par_agent, SEUIL_AGENT, "agent")
    n += afficher_alertes(f"bureaux / ports sur les {FENETRE_RECENT} derniers jours", par_bureau_recent, SEUIL_RECENT, "bureau")
    print(f"\nTotal : {n} alerte(s)")
    return par_type


if __name__ == "__main__":
    verifier_sla()