import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.db.base import Base
from app.db.session import engine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)

# Estado da inicialização do banco. False = app no ar em modo degradado
# (sem DB); /ready tenta (re)inicializar e volta a True quando o DB responde.
DB_READY = False
_DB_INIT_ATTEMPTS = 5
_DB_INIT_BACKOFF_BASE_S = 2.0
_DB_INIT_TIMEOUT_S = 10.0
_DB_INIT_COOLDOWN_S = 60.0
_last_db_init_attempt_at = 0.0


async def _init_db_once() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def ensure_db_initialized() -> bool:
    """Tenta inicializar o banco com retry + backoff. Nunca levanta exceção:
    retorna False se o DB seguir indisponível (o app continua no ar, degradado).
    Respeita um cooldown entre séries de tentativas para não sobrecarregar o
    banco a cada chamada de /ready."""
    global DB_READY, _last_db_init_attempt_at
    if DB_READY:
        return True
    now = time.monotonic()
    if now - _last_db_init_attempt_at < _DB_INIT_COOLDOWN_S:
        return False
    _last_db_init_attempt_at = now
    for attempt in range(1, _DB_INIT_ATTEMPTS + 1):
        try:
            await asyncio.wait_for(_init_db_once(), timeout=_DB_INIT_TIMEOUT_S)
        except Exception as exc:
            logging.error(
                "DB init tentativa %s/%s falhou: %s: %s",
                attempt,
                _DB_INIT_ATTEMPTS,
                type(exc).__name__,
                exc,
            )
            if attempt < _DB_INIT_ATTEMPTS:
                await asyncio.sleep(_DB_INIT_BACKOFF_BASE_S * (2 ** (attempt - 1)))
        else:
            DB_READY = True
            logging.info("DB inicializado (tentativa %s/%s).", attempt, _DB_INIT_ATTEMPTS)
            return True
    logging.error(
        "DB indisponível após %s tentativas; app segue no ar em modo degradado.",
        _DB_INIT_ATTEMPTS,
    )
    return False


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Antes: qualquer falha de DB aqui abortava o startup e o uvicorn saía
    # com status 3 -> o Render reiniciava em loop. Agora o app sobe degradado
    # e se recupera sozinho quando o DB volta (via /ready).
    await ensure_db_initialized()
    yield


app = FastAPI(title="Public Data Monitor", lifespan=lifespan)
app.include_router(router)


@app.get("/ready", summary="Readiness check (banco de dados)")
async def readiness():
    """Liveness continua em /health (sempre 200 com o processo no ar).
    /ready reflete o banco: 200 quando o DB responde, 503 degradado quando não."""
    if await ensure_db_initialized():
        return {"status": "ok", "db": "up"}
    return JSONResponse(
        status_code=503,
        content={"status": "degraded", "db": "down"},
    )
