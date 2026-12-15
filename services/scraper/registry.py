import os

from services.shared.feeds import get_feeds

INTERVAL = int(os.getenv('SCRAPE_INTERVAL_SECONDS', '300'))
USER_AGENT = 'Vantage/1.0 (+https://github.com/muneeb-anjum0/vantage)'
BROWSER_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}


def registry():
    return {feed['id']: feed for feed in get_feeds()}
