import os

RABBITMQ_URL = os.environ["RABBITMQ_URL"]
EVENTS_EXCHANGE = "loyalty.events"
QUEUE_NAME = "analytics.events"