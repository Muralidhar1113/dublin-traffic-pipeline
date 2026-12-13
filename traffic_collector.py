
# DUBLIN TRAFFIC DATA COLLECTOR

import logging
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

import requests


# CONFIGURATION
API_KEY = os.environ.get("TOMTOM_API_KEY")

if not API_KEY:
    raise ValueError("TOMTOM_API_KEY environment variable is missing.")

TOMTOM_URL = (
    "https://api.tomtom.com/traffic/services/"
    "4/flowSegmentData/absolute/10/json"
)

DATABASE = "traffic.db"

# ALL 10 MONITORED DUBLIN ROADS
LOCATIONS = {
    "O'Connell Street": (53.3498, -6.2603),
    "Dame Street": (53.3445, -6.2672),
    "College Green": (53.3438, -6.2597),
    "Pearse Street": (53.3439, -6.2489),
    "St Stephen's Green": (53.3382, -6.2591),
    "Parnell Square": (53.35350, -6.26549),
    "Parnell Street": (53.34990, -6.26822),
    "Westmoreland Street": (53.34580, -6.25897),
    "D'Olier Street": (53.34649, -6.25823),
    "Nassau Street": (53.34290, -6.25777)
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)


# FETCH TRAFFIC DATA FROM TOMTOM
def fetch_traffic():

    records = []

    session = requests.Session()

    for road, (latitude, longitude) in LOCATIONS.items():

        params = {
            "key": API_KEY,
            "point": f"{latitude},{longitude}",
            "unit": "KMPH"
        }

        try:

            response = session.get(
                TOMTOM_URL,
                params=params,
                timeout=30
            )

            response.raise_for_status()

            flow = response.json()["flowSegmentData"]

            current_speed = float(flow["currentSpeed"])
            free_flow_speed = float(flow["freeFlowSpeed"])
            confidence = float(flow["confidence"])

            # CALCULATE CONGESTION PERCENTAGE
            if free_flow_speed > 0:

                congestion = (
                    (free_flow_speed - current_speed)
                    / free_flow_speed
                ) * 100

                congestion = max(
                    0,
                    min(100, congestion)
                )

            else:
                congestion = None

            # COLLECTION TIMESTAMP
            collection_time = datetime.now(
                timezone.utc
            ).isoformat()

            records.append({
                "collection_time": collection_time,
                "location": road,
                "latitude": latitude,
                "longitude": longitude,
                "current_speed": current_speed,
                "free_flow_speed": free_flow_speed,
                "congestion_percentage": congestion,
                "confidence": confidence
            })

            logging.info(
                "%s collected successfully | Speed: %.2f km/h | Congestion: %s",
                road,
                current_speed,
                round(congestion, 2) if congestion is not None else "N/A"
            )

        except requests.RequestException as error:

            logging.error(
                "API request failed for %s: %s",
                road,
                error
            )

        except (KeyError, ValueError, TypeError) as error:

            logging.error(
                "Invalid TomTom response for %s: %s",
                road,
                error
            )

    session.close()

    return records


# CREATE TABLE AND SAVE TRAFFIC DATA
def save_to_database(records):

    if not records:
        logging.warning("No traffic records available to save.")
        return

    database_path = Path(DATABASE)

    database_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with sqlite3.connect(DATABASE) as connection:

        # CREATE TABLE IF IT DOES NOT EXIST
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS live_traffic (
                collection_time TEXT,
                location TEXT,
                latitude REAL,
                longitude REAL,
                current_speed REAL,
                free_flow_speed REAL,
                congestion_percentage REAL,
                confidence REAL
            )
            """
        )

        # APPEND NEW READINGS
        connection.executemany(
            """
            INSERT INTO live_traffic (
                collection_time,
                location,
                latitude,
                longitude,
                current_speed,
                free_flow_speed,
                congestion_percentage,
                confidence
            )
            VALUES (
                :collection_time,
                :location,
                :latitude,
                :longitude,
                :current_speed,
                :free_flow_speed,
                :congestion_percentage,
                :confidence
            )
            """,
            records
        )

        connection.commit()

        total_records = connection.execute(
            "SELECT COUNT(*) FROM live_traffic"
        ).fetchone()[0]

    logging.info(
        "%s new traffic records saved.",
        len(records)
    )

    logging.info(
        "Total historical traffic records: %s",
        total_records
    )


# MAIN EXECUTION
if __name__ == "__main__":

    logging.info("Starting Dublin traffic collection.")

    traffic_records = fetch_traffic()

    save_to_database(traffic_records)

    logging.info(
        "Traffic collection completed. Successful road readings: %s/%s",
        len(traffic_records),
        len(LOCATIONS)
    )
