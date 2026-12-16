import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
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

DIST = Path(__file__).parent / 'static' / 'dist'
app.mount('/assets', StaticFiles(directory=DIST / 'assets', check_dir=False), name='spa-assets')


@app.get('/', include_in_schema=False)
@app.get('/{path:path}', include_in_schema=False)
def spa(request: Request, path: str = ''):
    # Missing API routes and asset requests should never return the SPA document.
    if path and (path.split('/')[0] in {'api', 'assets', 'fonts'} or
                 'text/html' not in request.headers.get('accept', '') or '.' in path.rsplit('/', 1)[-1]):
        raise HTTPException(404, 'Not found')
    index = DIST / 'index.html'
    if not index.is_file():
        raise HTTPException(503, 'Frontend build is unavailable')
    return FileResponse(index, headers={'Cache-Control': 'no-cache'})
