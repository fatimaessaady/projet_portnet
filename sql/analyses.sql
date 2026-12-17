
SELECT
    t.annee,
    t.mois,
    t.mois_nom,
    COUNT(*) AS nb_operations
FROM Fait_Operations f
JOIN Dim_Temps t ON f.id_temps_creation = t.id_temps
GROUP BY t.annee, t.mois
ORDER BY t.annee, t.mois;

SELECT
    b.nom_bureau,
    ROUND(AVG(f.delai_traitement_jours), 2) AS delai_moyen_jours,
    COUNT(*) AS nb_dossiers_traites
FROM Fait_Operations f
JOIN Dim_Bureau b ON f.id_bureau = b.id_bureau
WHERE f.delai_traitement_jours IS NOT NULL
GROUP BY b.nom_bureau
ORDER BY delai_moyen_jours DESC;



SELECT
    a.nom_agent,
    b.nom_bureau,
    COUNT(*) AS nb_dossiers_traites
FROM Fait_Operations f
JOIN Dim_Agent a ON f.id_agent = a.id_agent
JOIN Dim_Bureau b ON f.id_bureau = b.id_bureau
GROUP BY a.nom_agent, b.nom_bureau
ORDER BY nb_dossiers_traites DESC;



SELECT
    e.libelle_etat,
    COUNT(*) AS nb_dossiers,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM Fait_Operations), 2) AS pourcentage
FROM Fait_Operations f
JOIN Dim_Etat e ON f.id_etat = e.id_etat
GROUP BY e.libelle_etat
ORDER BY nb_dossiers DESC;



SELECT
    b.nom_bureau,
    e.libelle_etat,
    COUNT(*) AS nb_dossiers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY b.nom_bureau), 2) AS pourcentage_dans_bureau
FROM Fait_Operations f
JOIN Dim_Bureau b ON f.id_bureau = b.id_bureau
JOIN Dim_Etat e ON f.id_etat = e.id_etat
GROUP BY b.nom_bureau, e.libelle_etat
ORDER BY b.nom_bureau, nb_dossiers DESC;



SELECT
    top.libelle_type_operation,
    COUNT(*) AS nb_operations,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM Fait_Operations), 2) AS pourcentage
FROM Fait_Operations f
JOIN Dim_TypeOperation top ON f.id_type_operation = top.id_type_operation
GROUP BY top.libelle_type_operation
ORDER BY nb_operations DESC;


SELECT
    b.nom_bureau,
    top.libelle_type_operation,
    COUNT(*) AS nb_operations
FROM Fait_Operations f
JOIN Dim_Bureau b ON f.id_bureau = b.id_bureau
JOIN Dim_TypeOperation top ON f.id_type_operation = top.id_type_operation
GROUP BY b.nom_bureau, top.libelle_type_operation
ORDER BY b.nom_bureau, nb_operations DESC;



SELECT
    motif_rejet,
    COUNT(*) AS nb_occurrences
FROM Fait_Operations
WHERE motif_rejet IS NOT NULL
GROUP BY motif_rejet
ORDER BY nb_occurrences DESC
LIMIT 5;


SELECT
    b.nom_bureau,
    COUNT(*) AS nb_dossiers_en_cours
FROM Fait_Operations f
JOIN Dim_Bureau b ON f.id_bureau = b.id_bureau
JOIN Dim_Etat e ON f.id_etat = e.id_etat
WHERE e.libelle_etat = 'En cours de traitement'
GROUP BY b.nom_bureau
ORDER BY nb_dossiers_en_cours DESC;