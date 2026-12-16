import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from services.api.db import migrate
from services.api.routes import analytics, corpus, health, search, threads


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(migrate)
    yield


app = FastAPI(title='Vantage', version='3.0', lifespan=lifespan)
app.mount('/fonts', StaticFiles(directory=Path(__file__).parent / 'static' / 'fonts'), name='fonts')
app.include_router(health.router)
app.include_router(search.router)
app.include_router(threads.router)
app.include_router(analytics.router)
app.include_router(corpus.router)
