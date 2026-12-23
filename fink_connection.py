"""Connect to the Fink live alert stream and print raw SN Ia alerts."""

import os
import sys
from pprint import pprint

from dotenv import load_dotenv
from fink_client.consumer import AlertConsumer

load_dotenv()

# Only normal Ia: peculiar subtypes (91T, 91bg, Iax) have different peak luminosities.
SN_IA_TNS_CLASSES = {"SN Ia"}

POLL_TIMEOUT_SECONDS = 10
MAX_ALERTS = None  # None = run until interrupted


def build_config() -> dict:
    """Read Fink broker credentials from environment variables."""
    required = ["FINK_USERNAME", "FINK_SERVERS", "FINK_GROUP_ID"]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            f"Missing required env vars: {', '.join(missing)}. "
            f"Set them in a .env file (see CLAUDE.md)."
        )

    return {
        "username": os.environ["FINK_USERNAME"],
        "bootstrap.servers": os.environ["FINK_SERVERS"],
        "group.id": os.environ["FINK_GROUP_ID"],
    }


def is_sn_ia(alert: dict) -> bool:
    """Return True if TNS spectroscopically classifies the alert as a normal SN Ia."""
    return alert.get("tns") in SN_IA_TNS_CLASSES


def stream_alerts() -> None:
    config = build_config()
    topics = os.getenv("FINK_TOPICS", "fink_sn_candidates_ztf").split(",")
    survey = os.getenv("FINK_SURVEY", "ztf")

    consumer = AlertConsumer(topics, config, survey=survey)
    print(f"Subscribed to topics: {topics} (survey={survey})", file=sys.stderr)

    seen = 0
    try:
        while MAX_ALERTS is None or seen < MAX_ALERTS:
            topic, alert, key = consumer.poll(timeout=POLL_TIMEOUT_SECONDS)
            if alert is None:
                continue
            if not is_sn_ia(alert):
                continue
            print(f"\n--- Alert from topic={topic} ---")
            pprint(alert)
            seen += 1
    except KeyboardInterrupt:
        print("\nInterrupted by user.", file=sys.stderr)
    finally:
        consumer.close()


if __name__ == "__main__":
    stream_alerts()
