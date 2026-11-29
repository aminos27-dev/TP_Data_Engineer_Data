"""
À compléter : ingestion de l'entité `passengers`, découpée en 3 fonctions bronze/silver/gold
(même structure que `ingest_airports.py`, à utiliser comme modèle).
"""
from datetime import date
from common import fetch_csv, BRONZE_DIR, get_connection
from pathlib import Path


def ingest_bronze(day: date = None, init: bool = False):
    # TODO : télécharger les deux snapshots (EN et FR) du jour (ou de init/) vers bronze/.
    for langue in ("en", "fr"):
        if init:
            fetch_csv("init", f"passengers_{langue}.csv")
        else:
            assert day is not None
            nom_fichier = f"passengers_{langue}_{day.isoformat()}.csv"
            fetch_csv("2025-09", nom_fichier)


def create_silver_table(con):
    # TODO : créer silver_passengers avec un schéma de table UNIQUE
    # + is_active + deleted_date + insert_timestamp/update_timestamp (cf. ingest_airports.py).
    con.execute("""
        CREATE TABLE IF NOT EXISTS silver_passengers (
            passenger_id VARCHAR PRIMARY KEY,
            first_name VARCHAR,
            last_name VARCHAR,
            gender VARCHAR,
            nationality VARCHAR,
            email VARCHAR,
            birth_date DATE,
            signup_date DATE,
            is_active BOOLEAN,
            deleted_date DATE,
            insert_timestamp TIMESTAMP,
            update_timestamp TIMESTAMP
        )
    """)


def ingest_silver(day: date = None, init: bool = False):
    # TODO : chargement de la données dans dans silver_passengers par passenger_id
    if init:
        dossier = Path(BRONZE_DIR) / "init"
        suffixe = ""
        date_export = date(2025, 8, 31)
    else:
        assert day is not None
        dossier = Path(BRONZE_DIR) / "2025-09"
        suffixe = f"_{day.isoformat()}"
        date_export = day

    fichier_en = dossier / f"passengers_en{suffixe}.csv"
    fichier_fr = dossier / f"passengers_fr{suffixe}.csv"

    with get_connection() as con:
        create_silver_table(con)
        con.execute("BEGIN TRANSACTION")

        # Réunir les deux sources avec les mêmes colonnes et les mêmes formats
        con.execute("""
            CREATE TEMP TABLE passagers_du_jour AS
            SELECT passenger_id, first_name, last_name, gender, nationality, email,
                   CAST(birth_date AS DATE) AS birth_date,
                   CAST(signup_date AS DATE) AS signup_date
            FROM read_csv(?, all_varchar = true)

            UNION ALL

            SELECT id_passager AS passenger_id,
                   prenom AS first_name,
                   nom AS last_name,
                   CASE genre
                       WHEN 'Homme' THEN 'Male'
                       WHEN 'Femme' THEN 'Female'
                       ELSE genre
                   END AS gender,
                   nationalite AS nationality,
                   email,
                   CAST(strptime(date_naissance, '%d/%m/%Y') AS DATE) AS birth_date,
                   CAST(strptime(date_inscription, '%d/%m/%Y') AS DATE) AS signup_date
            FROM read_csv(?, all_varchar = true)
        """, [str(fichier_en), str(fichier_fr)])

        # Insérer les nouveaux passagers et actualiser les fiches déjà connues
        con.execute("""
            INSERT INTO silver_passengers BY NAME
            SELECT *, TRUE AS is_active, CAST(NULL AS DATE) AS deleted_date,
                   now() AS insert_timestamp, now() AS update_timestamp
            FROM passagers_du_jour
            ON CONFLICT (passenger_id) DO UPDATE SET
                first_name = excluded.first_name,
                last_name = excluded.last_name,
                gender = excluded.gender,
                nationality = excluded.nationality,
                email = excluded.email,
                birth_date = excluded.birth_date,
                signup_date = excluded.signup_date,
                is_active = TRUE,
                deleted_date = NULL,
                update_timestamp = now()
        """)

        # Désactiver un passager seulement s’il est absent des deux sources
        con.execute("""
            UPDATE silver_passengers
            SET is_active = FALSE, deleted_date = ?, update_timestamp = now()
            WHERE is_active
              AND passenger_id NOT IN (SELECT passenger_id FROM passagers_du_jour)
        """, [date_export])

        con.execute("COMMIT")


def ingest_gold():
    # TODO : reconstruire la/les table(s) de gold avec les données passengers à partir de silver_passengers
    date_reference = date(2025, 9, 30)

    with get_connection() as con:
        con.execute("""
            CREATE OR REPLACE TABLE dim_passenger AS
            WITH ages AS (
                SELECT *,
                       CASE WHEN birth_date <= ?
                            THEN year(age(?, birth_date))
                       END AS age_years
                FROM silver_passengers
            )
            SELECT *,
                   CASE
                       WHEN age_years IS NULL THEN 'Inconnue'
                       WHEN age_years < 18 THEN '0-17'
                       WHEN age_years < 25 THEN '18-24'
                       WHEN age_years < 35 THEN '25-34'
                       WHEN age_years < 45 THEN '35-44'
                       WHEN age_years < 55 THEN '45-54'
                       WHEN age_years < 65 THEN '55-64'
                       ELSE '65+'
                   END AS age_group
            FROM ages
        """, [date_reference, date_reference])


def init():
    ingest_bronze(init=True)
    ingest_silver(init=True)
    ingest_gold()
    print("Passagers (init) ingérés.")


if __name__ == "__main__":
    init()
