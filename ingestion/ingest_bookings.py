"""
À compléter : ingestion de l'entité `bookings`, découpée en 3 fonctions bronze/silver/gold
(même structure que `ingest_airports.py`, à utiliser comme modèle).
"""
from datetime import date
from common import fetch_csv, BRONZE_DIR, get_connection
from pathlib import Path


def ingest_bronze(day: date = None, init: bool = False):
    # TODO : télécharger le fichier bookings du jour (ou de init/) vers bronze/.
    if init :
        fetch_csv("init", "bookings.csv")
    else :
        assert day is not None
        nom_fichier = f"bookings_{day.isoformat()}.csv"
        fetch_csv("2025-09", nom_fichier)


def create_silver_table(con):
    # TODO : créer silver_bookings (colonnes du CSV source + insert_timestamp/update_timestamp, cf. ingest_airports.py).
    con.execute("""
        CREATE TABLE IF NOT EXISTS silver_bookings (
            booking_id VARCHAR PRIMARY KEY,
            passenger_id VARCHAR,
            flight_id VARCHAR,
            airport_id VARCHAR,
            seat_class VARCHAR,
            amount DECIMAL(18, 2),
            currency VARCHAR,
            booking_date DATE,
            booking_channel VARCHAR,
            insert_timestamp TIMESTAMP,
            update_timestamp TIMESTAMP
        )
    """)


def ingest_silver(day: date = None, init: bool = False):
    # TODO : relire le fichier du jour depuis bronze/ et charger les lignes dans silver_bookings.
    if init:
        chemin = Path(BRONZE_DIR) / "init" / "bookings.csv"
    else:
        assert day is not None
        chemin = Path(BRONZE_DIR) / "2025-09" / f"bookings_{day.isoformat()}.csv"

    with get_connection() as con:
        create_silver_table(con)
        con.execute("""
            INSERT INTO silver_bookings BY NAME
            SELECT *, now() AS insert_timestamp, now() AS update_timestamp
            FROM read_csv(?, all_varchar = true)
            ON CONFLICT (booking_id) DO NOTHING
        """, [str(chemin)])


def ingest_gold():
    # TODO : reconstruire la/les table(s) de gold avec les données booking à partir de silver_bookings. 
    with get_connection() as con:
        con.execute("BEGIN TRANSACTION")

        con.execute("""
            CREATE OR REPLACE TABLE fact_booking AS
            SELECT b.*,
                   b.amount * CAST(c.rate_to_eur AS DECIMAL(6, 2)) AS amount_eur
            FROM silver_bookings AS b
            LEFT JOIN dim_currency AS c ON b.currency = c.currency
        """)

        # Préparer la première exécution et les bases créées avant les horodatages
        con.execute("""
            CREATE TABLE IF NOT EXISTS agg_daily_airline_revenue (
                booking_date DATE,
                airline VARCHAR
            )
        """)
        con.execute("""
            ALTER TABLE agg_daily_airline_revenue
            ADD COLUMN IF NOT EXISTS insert_timestamp TIMESTAMP
        """)

        con.execute("""
            CREATE OR REPLACE TABLE agg_daily_airline_revenue AS
            WITH totaux AS (
                SELECT b.booking_date,
                       f.airline,
                       COUNT(*) AS booking_count,
                       SUM(b.amount_eur) AS revenue_eur
                FROM fact_booking AS b
                LEFT JOIN dim_flight AS f ON b.flight_id = f.flight_id
                GROUP BY b.booking_date, f.airline
            )
            SELECT totaux.*,
                   COALESCE(ancien.insert_timestamp, now()::TIMESTAMP) AS insert_timestamp,
                   now()::TIMESTAMP AS update_timestamp
            FROM totaux
            LEFT JOIN agg_daily_airline_revenue AS ancien
                ON totaux.booking_date IS NOT DISTINCT FROM ancien.booking_date
               AND totaux.airline IS NOT DISTINCT FROM ancien.airline
        """)

        con.execute("COMMIT")


def init():
    ingest_bronze(init=True)
    ingest_silver(init=True)
    ingest_gold()
    print("Réservations (init) ingérés.")


if __name__ == "__main__":
    init()
