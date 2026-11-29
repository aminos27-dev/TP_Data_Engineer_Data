"""
À compléter : ingestion de l'entité `flights`, découpée en 3 fonctions bronze/silver/gold
(même structure que `ingest_airports.py`, à utiliser comme modèle).
"""
from datetime import date
from pathlib import Path
from common import BRONZE_DIR, fetch_csv, get_connection


def ingest_bronze(day: date = None, init: bool = False):
    # TODO : télécharger le snapshot flights du jour (ou de init/) vers bronze/.
    if init:
        fetch_csv("init", "flights.csv")
    else:
        assert day is not None
        nom_fichier = f"flights_{day.isoformat()}.csv"
        fetch_csv("2025-09", nom_fichier)


def create_silver_table(con):
    # TODO : créer silver_flights (colonnes du CSV source + is_active + deleted_date
    # + insert_timestamp/update_timestamp, cf. ingest_airports.py).
    con.execute("""
        CREATE TABLE IF NOT EXISTS silver_flights (
            flight_id VARCHAR PRIMARY KEY,
            flight_number VARCHAR,
            airline VARCHAR,
            origin_airport_id VARCHAR,
            destination_airport_id VARCHAR,
            flight_date DATE,
            departure_time TIME,
            arrival_time TIME,
            aircraft_type VARCHAR,
            is_active BOOLEAN,
            deleted_date DATE,
            insert_timestamp TIMESTAMP,
            update_timestamp TIMESTAMP
        )
    """)


def ingest_silver(day: date = None, init: bool = False):
    # TODO : chargement de la données dans silver_flights par flight_id 
    if init:
        chemin = Path(BRONZE_DIR) / "init" / "flights.csv"
    else:
        assert day is not None
        chemin = Path(BRONZE_DIR) / "2025-09" / f"flights_{day.isoformat()}.csv"

    date_export = date(2025, 8, 31) if init else day

    with get_connection() as con:
        create_silver_table(con)
        con.execute("BEGIN TRANSACTION")

        con.execute(
            "CREATE TEMP TABLE vols_du_jour AS SELECT * FROM read_csv(?)",
            [str(chemin)],
        )

        # Insérer les nouveaux vols et actualiser ceux déjà connus
        con.execute("""
            INSERT INTO silver_flights BY NAME
            SELECT *, TRUE AS is_active, CAST(NULL AS DATE) AS deleted_date,
                   now() AS insert_timestamp, now() AS update_timestamp
            FROM vols_du_jour
            ON CONFLICT (flight_id) DO UPDATE SET
                flight_number = excluded.flight_number,
                airline = excluded.airline,
                origin_airport_id = excluded.origin_airport_id,
                destination_airport_id = excluded.destination_airport_id,
                flight_date = excluded.flight_date,
                departure_time = excluded.departure_time,
                arrival_time = excluded.arrival_time,
                aircraft_type = excluded.aircraft_type,
                is_active = TRUE,
                deleted_date = NULL,
                update_timestamp = now()
        """)

        # Désactiver les vols jusque-là actifs qui sont absents du CSV
        con.execute("""
            UPDATE silver_flights
            SET is_active = FALSE, deleted_date = ?, update_timestamp = now()
            WHERE is_active
              AND flight_id NOT IN (SELECT flight_id FROM vols_du_jour)
        """, [date_export])

        con.execute("COMMIT")

def ingest_gold():
    # TODO : reconstruire la/les table(s) de gold avec les données flights à partir de silver_flights
    with get_connection() as con:
        con.execute("""
            CREATE OR REPLACE TABLE dim_flight AS
            SELECT *,
                   date_diff('minute', departure_time, arrival_time)
                   + CASE WHEN arrival_time < departure_time THEN 1440 ELSE 0 END
                   AS duration_minutes
            FROM silver_flights
        """)


def init():
    ingest_bronze(init=True)
    ingest_silver(init=True)
    ingest_gold()
    print("Vols (init) ingérés.")


if __name__ == "__main__":
    init()
