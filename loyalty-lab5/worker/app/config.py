import os

DATABASE_URL = os.environ["DATABASE_URL"]
RABBITMQ_URL = os.environ["RABBITMQ_URL"]

OPERATIONS_EXCHANGE = "loyalty"
OPERATIONS_QUEUE = "operations"
OPERATIONS_ROUTING_KEY = "operation"

EVENTS_EXCHANGE = "loyalty.events"
NOTIFIER_QUEUE = "notifier.events"
ANALYTICS_QUEUE = "analytics.events"