"""Paramètres communs de la mission : sources, périmètre et schéma des photos."""

URL_STATIQUE = "https://transport.data.gouv.fr/resources/84013/download"
URL_DYNAMIQUE = "https://transport.data.gouv.fr/resources/84098/download"

DEPARTEMENTS_IDF = ("75", "77", "78", "91", "92", "93", "94", "95")
NOMS_DEPARTEMENTS = {
    "75": "Paris",
    "77": "Seine-et-Marne",
    "78": "Yvelines",
    "91": "Essonne",
    "92": "Hauts-de-Seine",
    "93": "Seine-Saint-Denis",
    "94": "Val-de-Marne",
    "95": "Val-d'Oise",
}

FUSEAU_JOURNEE = "Europe/Paris"  # une journée de collecte = une date à Paris
FENETRE_ACTIVITE_HEURES = 24  # un point est actif si son horodatage date de moins de 24 h
TOLERANCE_FUTUR_HEURES = 1  # horodatage plus en avance que ça : jugé faux, point non actif

# Colonnes lues dans le fichier statique (49 colonnes au total, on n'en garde que 8)
COLONNES_STATIQUE = [
    "id_pdc_itinerance",
    "code_insee_commune",
    "adresse_station",
    "puissance_nominale",
    "consolidated_longitude",
    "consolidated_latitude",
    "consolidated_is_lon_lat_correct",
    "date_maj",
]

# Colonnes lues dans le fichier dynamique (les états par prise sont peu remplis, on les ignore)
COLONNES_DYNAMIQUE = ["id_pdc_itinerance", "etat_pdc", "occupation_pdc", "horodatage"]

# Colonnes de la table de référence IDF, dans l'ordre
COLONNES_REFERENCE = [
    "id_pdc_itinerance",
    "departement",
    "source_departement",
    "code_commune",
    "puissance_kw",
    "longitude",
    "latitude",
    "coordonnees_fiables",
]

# Colonnes des photos journalières, dans l'ordre
COLONNES_PHOTO = [
    "horodatage_collecte",
    "type_ligne",
    "id_pdc_itinerance",
    "etat_pdc",
    "occupation_pdc",
    "horodatage",
]
COLONNES_SUIVIES = ["etat_pdc", "occupation_pdc", "horodatage"]  # un changement => ligne écrite

TYPE_COMPLETE = "complete"  # ligne de la photo complète du premier passage de la journée
TYPE_CHANGEMENT = "changement"  # ligne écrite car l'état, l'occupation ou l'horodatage a changé
