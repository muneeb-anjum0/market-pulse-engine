import os, threading
lock = threading.Lock()
connection = None

def trends(hours):
    import duckdb
    global connection
    with lock:
        if connection is None:
            candidate = duckdb.connect(config={'memory_limit':'256MB','threads':2})
            candidate.execute("SET custom_extension_repository='https://extensions.duckdb.org'")
            candidate.execute('INSTALL postgres; LOAD postgres')
            dsn = os.environ['DATABASE_URL'].replace("'", "''")
            candidate.execute(f"ATTACH '{dsn}' AS pg (TYPE POSTGRES, READ_ONLY)")
            connection = candidate
        def rows(sql, parameters):
            cur = connection.execute(sql, parameters)
            names = [c[0] for c in cur.description]
            return [dict(zip(names, row)) for row in cur.fetchall()]
        base = " FROM pg.public.raw_articles a JOIN pg.public.enriched_insights e ON a.id=e.article_id WHERE a.scraped_at >= current_timestamp - ? * INTERVAL '1 hour' "
        return {
            'sources': rows('SELECT source,sentiment_label,count(*) AS count' + base + 'GROUP BY 1,2', [hours]),
            'hourly': rows("SELECT CAST(date_trunc('hour',scraped_at) AS VARCHAR) AS hour,count(*) AS count,avg(sentiment_score) AS sentiment" + base.replace(' JOIN ', ' LEFT JOIN ') + 'GROUP BY 1 ORDER BY 1', [hours]),
            'momentum': rows("SELECT source, avg(CASE WHEN scraped_at >= current_timestamp - ? * INTERVAL '1 minute' THEN sentiment_score END) - avg(CASE WHEN scraped_at < current_timestamp - ? * INTERVAL '1 minute' THEN sentiment_score END) AS shift" + base + 'GROUP BY source ORDER BY shift DESC NULLS LAST', [hours*30, hours*30, hours])
        }
