import os

RABBITMQ_URL = os.environ["RABBITMQ_URL"]
MIN_DELAY_MS = int(os.environ.get("MIN_DELAY_MS", "200"))
MAX_DELAY_MS = int(os.environ.get("MAX_DELAY_MS", "1500"))
UNSUBSCRIBED = {c.strip() for c in os.environ.get("UNSUBSCRIBED", "").split(",") if c.strip()}

EVENTS_EXCHANGE = "loyalty.events"
QUEUE_NAME = "notifier.events"