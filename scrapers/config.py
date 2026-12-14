import os
from shared.feeds import FEEDS

INTERVAL = int(os.getenv("SCRAPE_INTERVAL_SECONDS", "300"))
SOURCES = {feed["id"]: feed["urls"] for feed in FEEDS}
USER_AGENT = "linux:market-pulse-engine:v1.0"

BROWSER_HEADERS = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36', 'Accept': 'application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8', 'Accept-Language': 'en-US,en;q=0.9'}
