-- Indicateurs par commune (Paris par arrondissement).
-- Tables attendues : sdes (parc de voitures), zones (INSEE par IRIS), points (IRVE rattachés).
-- $coef : poids d'un hybride rechargeable (0,5 dans l'hypothèse centrale).

WITH menages AS (
    SELECT
        code_commune,
        CASE WHEN code_commune LIKE '751%' THEN '75056' ELSE code_commune END AS code_sdes,
        SUM(rp_voit1p) AS menages_motorises,
        SUM(GREATEST(rp_voit1p - rp_garl, 0)) AS menages_sans_place
    FROM zones
    GROUP BY 1, 2
),
parc AS (
    SELECT
        geocode_commune AS code_sdes,
        annee,
        SUM(CASE carburant WHEN 'Électrique' THEN numerateur
                           WHEN 'Hybride rechargeable' THEN $coef * numerateur
                           ELSE 0 END) AS equivalentes,
        SUM(numerateur) AS voitures
    FROM sdes
    WHERE annee IN (2025, 2026)
    GROUP BY 1, 2
),
parc_large AS (
    SELECT
        code_sdes,
        SUM(equivalentes) FILTER (WHERE annee = 2025) AS eq_2025,
        SUM(equivalentes) FILTER (WHERE annee = 2026) AS eq_2026,
        SUM(voitures) FILTER (WHERE annee = 2026) AS voitures
    FROM parc
    GROUP BY 1
),
offre AS (
    SELECT
        code_commune_gps AS code_commune,
        COUNT(*) AS points_charge,
        AVG(CASE WHEN puissance_kw >= 50 THEN 1.0 ELSE 0.0 END)
            FILTER (WHERE puissance_kw >= 1.3) AS part_rapide,
        SUM(LEAST(puissance_kw, 400)) FILTER (WHERE puissance_kw >= 1.3) AS puissance_kw
    FROM points
    WHERE idf_final AND iris_final IS NOT NULL
    GROUP BY 1
),
reparti AS (
    -- Un seul chiffre pour Paris : réparti entre arrondissements selon les ménages motorisés
    SELECT
        m.*,
        p.eq_2025 * m.menages_motorises / SUM(m.menages_motorises) OVER (PARTITION BY m.code_sdes)
            AS eq_2025,
        p.eq_2026 * m.menages_motorises / SUM(m.menages_motorises) OVER (PARTITION BY m.code_sdes)
            AS eq_2026,
        p.voitures * m.menages_motorises / SUM(m.menages_motorises) OVER (PARTITION BY m.code_sdes)
            AS voitures
    FROM menages m
    LEFT JOIN parc_large p USING (code_sdes)
)
SELECT
    r.code_commune,
    r.menages_motorises,
    r.menages_sans_place,
    COALESCE(r.eq_2025, 0) AS eq_2025,
    COALESCE(r.eq_2026, 0) AS eq_2026,
    COALESCE(r.voitures, 0) AS voitures,
    COALESCE(o.points_charge, 0) AS points_charge,
    r.eq_2026 / NULLIF(o.points_charge, 0) AS voitures_par_point,
    o.part_rapide,
    o.puissance_kw
FROM reparti r
LEFT JOIN offre o USING (code_commune)
ORDER BY r.code_commune;
