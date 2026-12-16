import os
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
pool=None
def get_pool():
    global pool
    if pool is None: pool=ConnectionPool(os.environ['DATABASE_URL'],min_size=1,max_size=6,kwargs={'row_factory':dict_row})
    return pool
def query(sql, args=()):
    with get_pool().connection() as conn:
        conn.execute('SET LOCAL hnsw.ef_search = 64')
        conn.execute('SET LOCAL hnsw.iterative_scan = strict_order')
        return conn.execute(sql, args).fetchall()


def migrate():
    from services.shared.search_schema import migration_files, SEARCH_SCHEMA
    with get_pool().connection() as conn:
        conn.execute("SET LOCAL lock_timeout='10s'")
        conn.execute('SELECT pg_advisory_xact_lock(68122417)')
        for migration in migration_files():
            conn.execute(migration.read_text(encoding='utf-8'), prepare=False)
        conn.execute(SEARCH_SCHEMA, prepare=False)
