"""
Configuration partagée par tous les scripts du pipeline PortNet.
Source unique de vérité : types d'opération, seuils SLA, lieux, états.
"""

# ---------------------------------------------------------------
# Types d'opération (issus des guides des 3 portails PortNet)
#   poids          : part relative du volume
#   sla            : délai cible en jours (hypothèse du projet, non documentée par PortNet)
#   delai          : délai moyen de traitement (jours) avant facteurs de contexte
#   logit_rejet    : propension de base au rejet (log-odds)
#   montant        : (mu, sigma) d'une loi log-normale en MAD, ou None
#   poids_kg       : (shape, scale) d'une loi gamma en kg, ou None
# ---------------------------------------------------------------
TYPES_OPERATION = [
    dict(nom="Déclaration Douanière (DUM)",   portail="Commerce Extérieur", poids=0.28, sla=5, delai=2.5, logit_rejet=-2.1, montant=(11.2, 1.1), poids_kg=(2.2, 1800)),
    dict(nom="Titre Domicilié",                portail="Commerce Extérieur", poids=0.12, sla=4, delai=2.0, logit_rejet=-2.4, montant=(11.0, 1.0), poids_kg=None),
    dict(nom="Titre Imputé",                   portail="Commerce Extérieur", poids=0.10, sla=4, delai=2.0, logit_rejet=-2.3, montant=(10.8, 1.0), poids_kg=None),
    dict(nom="Bon à Délivrer",                 portail="Commerce Extérieur", poids=0.05, sla=3, delai=1.2, logit_rejet=-3.2, montant=None,        poids_kg=(2.5, 800)),
    dict(nom="Contrôle Physique",              portail="Commerce Extérieur", poids=0.04, sla=6, delai=3.5, logit_rejet=-1.5, montant=None,        poids_kg=(2.5, 900)),
    dict(nom="Connaissement Import/Export",    portail="PORTS",              poids=0.10, sla=3, delai=1.6, logit_rejet=-1.9, montant=(11.6, 1.0), poids_kg=(3.0, 2500)),
    dict(nom="Escale",                         portail="PORTS",              poids=0.02, sla=2, delai=1.1, logit_rejet=-2.8, montant=None,        poids_kg=None),
    dict(nom="Manifeste MEAD Aérien",          portail="CARGO",              poids=0.09, sla=3, delai=1.3, logit_rejet=-2.3, montant=(10.2, 1.0), poids_kg=(2.0, 400)),
    dict(nom="Bon à Délivrer MEAD Aérien",     portail="CARGO",              poids=0.20, sla=3, delai=1.2, logit_rejet=-3.0, montant=(9.8, 1.0),  poids_kg=(2.0, 150)),
]
SLA_PAR_TYPE = {t["nom"]: t["sla"] for t in TYPES_OPERATION}
PORTAIL_PAR_TYPE = {t["nom"]: t["portail"] for t in TYPES_OPERATION}

# ---------------------------------------------------------------
# Lieux : (poids de volume, nombre d'agents, type de lieu)
# ---------------------------------------------------------------
LIEUX = {
    "Tanger Med":     (0.22, 5, "Port"),
    "Casablanca":     (0.22, 5, "Port"),
    "Agadir":         (0.09, 3, "Port"),
    "Nador":          (0.07, 2, "Port"),
    "Dakhla":         (0.04, 2, "Port"),
    "Marrakech":      (0.12, 3, "Bureau intérieur"),
    "Berrechid":      (0.10, 3, "Bureau intérieur"),
    "Fkih Ben Salah": (0.06, 2, "Bureau intérieur"),
    "Oujda":          (0.08, 2, "Bureau intérieur"),
}
PORTS = [l for l, (_, _, t) in LIEUX.items() if t == "Port"]

# ---------------------------------------------------------------
# Profils d'opérateur par portail : (profil, poids)
# ---------------------------------------------------------------
PROFILS_PAR_PORTAIL = {
    "Commerce Extérieur": [("Importateur", 0.50), ("Exportateur", 0.25), ("Transitaire", 0.25)],
    "PORTS":              [("Agent maritime", 0.50), ("Exploitant Portuaire", 0.20), ("Freight Forwarder", 0.30)],
    "CARGO":              [("MEAD", 0.40), ("Exploitant Aéroportuaire", 0.20), ("Expressiste", 0.40)],
}

# ---------------------------------------------------------------
# États : l'ordre définit les identifiants (stables à chaque exécution)
# ---------------------------------------------------------------
ORDRE_ETAT = {"Validé": 1, "Rejeté": 2, "Annulé": 3, "En cours de traitement": 4}

# ---------------------------------------------------------------
# Motifs (cohérents avec le type d'opération)
# ---------------------------------------------------------------
MOTIFS_REJET_PAR_TYPE = {
    "Déclaration Douanière (DUM)":     [("Nomenclature douanière erronée", 0.35), ("ICE / IF invalide", 0.25), ("Document justificatif manquant", 0.25), ("Pièce jointe illisible", 0.15)],
    "Titre Domicilié":                 [("Document justificatif manquant", 0.45), ("ICE / IF invalide", 0.30), ("Dépassement du délai de dépôt", 0.25)],
    "Titre Imputé":                    [("Dépassement du délai de dépôt", 0.45), ("Document justificatif manquant", 0.35), ("Pièce jointe illisible", 0.20)],
    "Bon à Délivrer":                  [("Document justificatif manquant", 0.50), ("Pièce jointe illisible", 0.50)],
    "Contrôle Physique":               [("Incohérence poids déclaré / poids constaté", 0.70), ("Nomenclature douanière erronée", 0.30)],
    "Connaissement Import/Export":     [("Incohérence poids déclaré / poids constaté", 0.55), ("Document justificatif manquant", 0.30), ("Pièce jointe illisible", 0.15)],
    "Escale":                          [("Dépassement du délai de dépôt", 0.60), ("Document justificatif manquant", 0.40)],
    "Manifeste MEAD Aérien":           [("Incohérence poids déclaré / poids constaté", 0.45), ("Document justificatif manquant", 0.35), ("Pièce jointe illisible", 0.20)],
    "Bon à Délivrer MEAD Aérien":      [("Document justificatif manquant", 0.55), ("Pièce jointe illisible", 0.45)],
}
MOTIFS_ANNULATION = [("Demande d'annulation de l'opérateur", 0.50), ("Doublon de dossier", 0.30), ("Erreur de saisie", 0.20)]

# ---------------------------------------------------------------
# Colonnes EXACTES exportées vers Power BI (ne pas modifier l'ordre :
# les requêtes Power Query de ton rapport utilisent "Columns = N")
# ---------------------------------------------------------------
EXPORT_COLUMNS = {
    "Dim_Temps": ["id_temps", "date", "jour", "mois", "mois_nom", "trimestre", "annee", "jour_semaine"],
    "Dim_Agent": ["id_agent", "nom_agent"],
    "Dim_Bureau": ["id_bureau", "nom_bureau", "type_lieu"],
    "Dim_TypeOperation": ["id_type_operation", "libelle_type_operation", "portail"],
    "Dim_Etat": ["id_etat", "libelle_etat", "ordre_etat"],
    "Fait_Operations": ["id_operation", "id_temps_creation", "id_temps_traitement", "id_agent",
                        "id_bureau", "id_type_operation", "id_etat", "type_operateur", "type_entite",
                        "delai_traitement_jours", "montant_mad", "poids_net_kg", "motif_rejet"],
}