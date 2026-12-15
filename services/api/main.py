import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from services.api.db import migrate
from services.api.routes import analytics, health, search


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(migrate)
    yield


app = FastAPI(title='Vantage', version='3.0', lifespan=lifespan)
app.include_router(health.router)
app.include_router(search.router)
app.include_router(analytics.router)
