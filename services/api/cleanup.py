"""Run with python -m services.api.cleanup after deploying the feed cleaner."""
from services.api import db
from services.shared.article_text import clean_body, publisher
from services.shared.feeds import get_feeds
from services.api.services.search_cache import client
from services.shared.corpus import revisions


def repair():
    names = {f['id']: f['name'] for f in get_feeds(False)}
    changed = 0
    with db.get_pool().connection() as conn:
        rows = conn.execute("""SELECT id, title, body, url, source FROM raw_articles
                               WHERE domain='news' AND status <> 'processing'""")
        for row in rows:
            body = clean_body(row['body']) if row['body'] else row['body']
            source = row['source']
            if source.casefold().rstrip('.') == row['title'].casefold().rstrip('.'):
                source = publisher(row, names)[:64]
            if (body, source) == (row['body'], row['source']):
                continue
            updated = conn.execute("""UPDATE raw_articles SET body=%s,source=%s,status='pending'
                WHERE id=%s AND body IS NOT DISTINCT FROM %s AND source=%s AND status <> 'processing'""",
                (body, source, row['id'], row['body'], row['source']))
            changed += updated.rowcount
    if changed:
        client().mset(revisions(('news',)))
    return changed


if __name__ == '__main__':
    print('Rows cleaned and queued:', repair())
