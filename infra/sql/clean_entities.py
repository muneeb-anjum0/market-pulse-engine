"""Run with: docker compose exec -T api python < sql/clean_entities.py"""
import os
import psycopg
from psycopg.types.json import Jsonb
from services.shared.entities import clean_entities

changed = 0
with psycopg.connect(os.environ['DATABASE_URL']) as conn:
    # Lock against worker writes; preserve articles, vectors and sentiment.
    conn.execute('LOCK TABLE enriched_insights IN SHARE ROW EXCLUSIVE MODE')
    with conn.cursor(name='entity_cleanup') as cursor:
        cursor.execute('SELECT article_id, entities, keywords FROM enriched_insights')
        for article_id, entities, keywords in cursor:
            cleaned = clean_entities(entities)
            new_keywords = sorted({entity['text'] for entity in cleaned})
            if cleaned != entities or new_keywords != keywords:
                conn.execute('UPDATE enriched_insights SET entities=%s, keywords=%s WHERE article_id=%s',
                             (Jsonb(cleaned), new_keywords, article_id))
                changed += 1
print(f'Cleaned {changed} insight rows in one transaction')
