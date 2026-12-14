import os
from shared.feeds import FEEDS

INTERVAL = int(os.getenv("SCRAPE_INTERVAL_SECONDS", "90"))
SOURCES = {feed["id"]: feed["urls"] for feed in FEEDS}
USER_AGENT = "linux:market-pulse-engine:v1.0"
