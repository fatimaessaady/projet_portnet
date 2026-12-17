"""
Génération d'un jeu de données synthétique mais réaliste des opérations PortNet.

v4 : les variables ne sont plus tirées indépendamment. Des liens réalistes sont
modélisés (et à documenter dans le rapport) :
  - volume : saisonnalité mensuelle, creux du Ramadan, jours ouvrés, légère croissance
  - répartition par bureau proportionnelle à leur taille (Tanger Med / Casablanca en tête)
  - délai : dépend du type d'opération, de la charge du bureau ce jour-là et de la
    vitesse de l'agent
  - rejet : dépend du type, du nombre de pièces jointes, du canal de dépôt,
    de l'ancienneté de l'opérateur, du montant et de la rigueur de l'agent
  - "En cours" : uniquement les dossiers récents + un petit stock de dossiers bloqués

Trois scénarios sont injectés volontairement pour donner des histoires à raconter
dans le dashboard :
  - Tanger Med : congestion depuis ~6 semaines (délais x1,5)
  - Agent_FKI_2 : agent nettement plus lent que ses collègues
  - Agent_OUJ_1 : agent plus strict (taux de rejet plus élevé)

La graine change chaque jour : chaque exécution du pipeline produit un nouveau lot.
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from portnet_config import (
    TYPES_OPERATION, LIEUX, PORTS, PROFILS_PAR_PORTAIL,
    MOTIFS_REJET_PAR_TYPE, MOTIFS_ANNULATION,
)

SEED = int(datetime.now().strftime("%Y%m%d"))   # nouvelle donnée chaque jour, reproductible dans la journée
rng = np.random.default_rng(SEED)

N = 10000
NOW = datetime.now().replace(microsecond=0)
DATE_FIN = NOW.replace(hour=0, minute=0, second=0)
DATE_DEBUT = datetime(2025, 1, 1)   # toujours le 1er du mois (pas de mois de départ incomplet)
DEBUT_INCIDENT = NOW - timedelta(days=42)          # congestion à Tanger Med

SAISON = {1: 1.00, 2: 0.92, 3: 0.88, 4: 1.02, 5: 1.05, 6: 1.05,
          7: 1.10, 8: 0.92, 9: 1.08, 10: 1.12, 11: 1.10, 12: 1.15}


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def tirage_pondere(options, taille):
    noms = [o[0] for o in options]
    p = np.array([o[1] for o in options], dtype=float)
    return rng.choice(noms, size=taille, p=p / p.sum())


# ---------------------------------------------------------------
# 1. Agents (liés à un lieu, avec une vitesse et une rigueur propres)
# ---------------------------------------------------------------
agents = []
agent_id = 1
for lieu_nom, (_, nb_agents, _) in LIEUX.items():
    for i in range(1, nb_agents + 1):
        nom = f"Agent_{lieu_nom[:3].upper()}_{i}"
        vitesse_ag = float(rng.lognormal(0, 0.12))
        rigueur_ag = float(rng.normal(0, 0.20))
        if nom == "Agent_FKI_2":
            vitesse_ag = 1.7          # scénario : agent lent
        if nom == "Agent_OUJ_1":
            rigueur_ag = 0.8          # scénario : agent strict
        agents.append(dict(id_agent=agent_id, nom_agent=nom, bureau=lieu_nom,
                           vitesse=vitesse_ag, rigueur=rigueur_ag,
                           poids_charge=float(rng.lognormal(0, 0.25))))
        agent_id += 1
df_agents = pd.DataFrame(agents)

# ---------------------------------------------------------------
# 2. Dates de création : saisonnalité, jours ouvrés, croissance
# ---------------------------------------------------------------
jours = pd.date_range(DATE_DEBUT, DATE_FIN, freq="D")
poids_jour = np.zeros(len(jours))
for i, j in enumerate(jours):
    f = SAISON[j.month] * (1 + 0.004 * i / 30)
    if datetime(2026, 2, 18) <= j.to_pydatetime() <= datetime(2026, 3, 19):
        f *= 0.80                                  # Ramadan
    f *= {5: 0.25, 6: 0.0}.get(j.weekday(), 1.0)  # samedi réduit, dimanche fermé
    poids_jour[i] = f
poids_jour /= poids_jour.sum()

idx_jour = rng.choice(len(jours), size=N, p=poids_jour)
heures = rng.choice(np.arange(8, 18), size=N, p=np.array([.10, .14, .14, .12, .06, .08, .13, .12, .08, .03]))
minutes = rng.integers(0, 60, size=N)
creation = pd.Series(pd.to_datetime(jours[idx_jour]) + pd.to_timedelta(heures, unit="h")
                     + pd.to_timedelta(minutes, unit="m"))
futur = creation > NOW
creation[futur] = creation[futur] - pd.Timedelta(days=1)   # jamais de dossier créé dans le futur

# ---------------------------------------------------------------
# 3. Type d'opération, lieu, agent
# ---------------------------------------------------------------
noms_types = [t["nom"] for t in TYPES_OPERATION]
idx_type = rng.choice(len(TYPES_OPERATION), size=N, p=[t["poids"] for t in TYPES_OPERATION])
type_op = np.array(noms_types)[idx_type]
portail = np.array([TYPES_OPERATION[i]["portail"] for i in idx_type])

noms_lieux = list(LIEUX)
p_tous = np.array([LIEUX[l][0] for l in noms_lieux]); p_tous /= p_tous.sum()
p_ports = np.array([LIEUX[l][0] if l in PORTS else 0 for l in noms_lieux]); p_ports /= p_ports.sum()
lieu = np.where(portail == "PORTS",
                rng.choice(noms_lieux, size=N, p=p_ports),
                rng.choice(noms_lieux, size=N, p=p_tous))

id_agent = np.zeros(N, dtype=int)
for l in noms_lieux:
    masque = lieu == l
    ag = df_agents[df_agents["bureau"] == l]
    pw = ag["poids_charge"].to_numpy(); pw = pw / pw.sum()
    id_agent[masque] = rng.choice(ag["id_agent"].to_numpy(), size=masque.sum(), p=pw)
agent_vitesse = df_agents.set_index("id_agent")["vitesse"]
agent_rigueur = df_agents.set_index("id_agent")["rigueur"]

# ---------------------------------------------------------------
# 4. Opérateur, canal, pièces jointes
# ---------------------------------------------------------------
type_operateur = np.empty(N, dtype=object)
for p_nom, profils in PROFILS_PAR_PORTAIL.items():
    m = portail == p_nom
    type_operateur[m] = tirage_pondere(profils, m.sum())
type_entite = np.where(
    np.isin(type_operateur, ["Importateur", "Exportateur", "Expressiste"]) & (rng.random(N) < 0.15),
    "Personne Physique", "Personne Morale")
operateur_nouveau = (rng.random(N) < 0.15).astype(int)
canal = rng.choice(["Web", "Mobile", "EDI"], size=N, p=[0.55, 0.15, 0.30])
nb_pieces = np.clip(rng.poisson(5, size=N), 1, 10)

# ---------------------------------------------------------------
# 5. Charge du bureau (nb de dossiers par agent le jour de la création)
# ---------------------------------------------------------------
df_tmp = pd.DataFrame({"lieu": lieu, "jour": creation.dt.normalize()})
charge_jour = df_tmp.groupby(["lieu", "jour"])["lieu"].transform("size").to_numpy()
nb_agents_lieu = np.array([LIEUX[l][1] for l in lieu])
charge_par_agent = charge_jour / nb_agents_lieu
ratio_charge = np.clip(charge_par_agent / charge_par_agent.mean(), 0.3, 3.0)

# ---------------------------------------------------------------
# 6. Délai de traitement
# ---------------------------------------------------------------
delai_moyen = np.array([TYPES_OPERATION[i]["delai"] for i in idx_type])
congestion = np.clip(0.8 + 0.2 * ratio_charge, 0.8, 1.5)
vitesse = agent_vitesse.loc[id_agent].to_numpy()
incident = (lieu == "Tanger Med") & (creation.to_numpy() >= np.datetime64(DEBUT_INCIDENT))
facteur_incident = np.where(incident, 1.5, 1.0)
bruit = rng.lognormal(0, 0.45, size=N)
delai = np.maximum(1, np.rint(delai_moyen * congestion * vitesse * facteur_incident * bruit)).astype(int)

# ---------------------------------------------------------------
# 7. Rejet / annulation
# ---------------------------------------------------------------
z = np.array([TYPES_OPERATION[i]["logit_rejet"] for i in idx_type], dtype=float)
z += -0.35 * (nb_pieces - 5)
z += 0.8 * operateur_nouveau
z += np.where(type_entite == "Personne Physique", 0.3, 0.0)
z += np.where(canal == "Mobile", 0.35, np.where(canal == "EDI", -0.5, 0.0))
z += agent_rigueur.loc[id_agent].to_numpy()
z += 0.15 * (ratio_charge - 1)
z += rng.normal(0, 0.3, size=N)

# montant / poids simulés (le montant sert aussi de variable explicative du rejet)
montant = np.full(N, np.nan)
poids_kg = np.full(N, np.nan)
for i, t in enumerate(TYPES_OPERATION):
    m = idx_type == i
    if t["montant"]:
        mu, sg = t["montant"]
        montant[m] = np.round(rng.lognormal(mu, sg, size=m.sum()), 2)
        z[m] += 0.25 * (np.log(montant[m]) - mu) / sg
    if t["poids_kg"]:
        sh, sc = t["poids_kg"]
        poids_kg[m] = np.round(rng.gamma(sh, sc, size=m.sum()), 1)

# calibrage : ~11 % de rejets en moyenne
lo, hi = -4.0, 4.0
for _ in range(40):
    mid = (lo + hi) / 2
    if sigmoid(z + mid).mean() > 0.11:
        hi = mid
    else:
        lo = mid
p_rejet = sigmoid(z + (lo + hi) / 2)
rejete = rng.random(N) < p_rejet
annule = rng.random(N) < (0.04 + 0.03 * (canal == "Mobile"))
rejete &= ~annule
delai = delai + np.where(rejete, rng.integers(1, 3, size=N), 0)   # reprise = délai supplémentaire

# ---------------------------------------------------------------
# 8. État final, dates de traitement, dossiers "en cours"
# ---------------------------------------------------------------
date_trait = creation + pd.to_timedelta(delai, unit="D")
age_jours = np.array((pd.Timestamp(NOW) - creation).dt.days)

en_cours = np.array(date_trait > pd.Timestamp(NOW))            # traitement pas encore terminé
p_bloque = 0.022 * np.where(type_op == "Contrôle Physique", 2.5, 1.0) * np.where(incident, 2.0, 1.0)
bloque = (age_jours > 10) & ~annule & ~rejete & (rng.random(N) < p_bloque)
en_cours |= bloque

etat = np.where(en_cours, "En cours de traitement",
        np.where(annule, "Annulé", np.where(rejete, "Rejeté", "Validé")))

motif = np.full(N, None, dtype=object)
for t in noms_types:
    m = (type_op == t) & (etat == "Rejeté")
    if m.any():
        motif[m] = tirage_pondere(MOTIFS_REJET_PAR_TYPE[t], m.sum())
m = etat == "Annulé"
if m.any():
    motif[m] = tirage_pondere(MOTIFS_ANNULATION, m.sum())

date_trait_out = date_trait.where(~en_cours, pd.NaT)
delai_out = pd.Series(delai, dtype="float").where(~en_cours, np.nan)

# ---------------------------------------------------------------
# 9. Assemblage (trié par date de création) et export
# ---------------------------------------------------------------
df_ops = pd.DataFrame({
    "date_creation": creation,
    "date_traitement": date_trait_out,
    "id_agent": id_agent,
    "bureau": lieu,
    "portail": portail,
    "type_operation": type_op,
    "type_operateur": type_operateur,
    "type_entite": type_entite,
    "etat": etat,
    "delai_traitement_jours": delai_out,
    "montant_mad": montant,
    "poids_net_kg": poids_kg,
    "motif_rejet": motif,
    # variables explicatives (gardées dans SQLite pour le ML, non exportées vers Power BI)
    "nb_pieces_jointes": nb_pieces,
    "canal_depot": canal,
    "operateur_nouveau": operateur_nouveau,
    "charge_par_agent": np.round(charge_par_agent, 2),
}).sort_values("date_creation").reset_index(drop=True)
df_ops.insert(0, "id_operation", df_ops.index + 1)

df_ops.to_csv("data/operations_raw.csv", index=False)
df_agents[["id_agent", "nom_agent", "bureau"]].to_csv("data/dim_agents.csv", index=False)

print(f"Graine : {SEED} | période : {DATE_DEBUT.date()} -> {DATE_FIN.date()}")
print(f"Total lignes : {len(df_ops)}")
print("\nÉtats (%) :");           print((df_ops['etat'].value_counts(normalize=True) * 100).round(1).to_string())
print("\nPortails (%) :");        print((df_ops['portail'].value_counts(normalize=True) * 100).round(1).to_string())
print("\nDélai moyen (jours) :", round(df_ops['delai_traitement_jours'].mean(), 2))