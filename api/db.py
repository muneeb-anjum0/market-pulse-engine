import os
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
pool=None
def get_pool():
    global pool
    if pool is None: pool=ConnectionPool(os.environ['DATABASE_URL'],min_size=1,max_size=6,kwargs={'row_factory':dict_row})
    return pool
def query(sql,args=()):
    with get_pool().connection() as conn: return conn.execute(sql,args).fetchall()
