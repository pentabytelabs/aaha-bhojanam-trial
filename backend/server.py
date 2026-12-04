from pathlib import Path
from dotenv import load_dotenv

backend_dir = Path(__file__).parent
# Keep machine-specific settings out of the shared source files.
load_dotenv(backend_dir / ".env")
load_dotenv(backend_dir / ".env.local", override=True)

import os  # noqa: E402
import logging  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402
from starlette.exceptions import HTTPException as StarletteHTTPException  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402
from core import client, APP_ENV  # noqa: E402
from seed import seed  # noqa: E402
import routes_public  # noqa: E402
import routes_staff  # noqa: E402
import routes_manage  # noqa: E402
import routes_print_bridge  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
app = FastAPI(title="AahaBhojanam API", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(routes_public.router)
app.include_router(routes_staff.router)
app.include_router(routes_manage.router)
app.include_router(routes_print_bridge.router)


@app.get("/api/health")
async def health():
    return {"ok": True, "env": APP_ENV}


app.add_middleware(
    CORSMiddleware,
    allow_credentials=False,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


class SPAStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


frontend_build = Path(os.environ.get("FRONTEND_BUILD_DIR", backend_dir.parent / "frontend" / "build"))
if frontend_build.is_dir():
    app.mount("/", SPAStaticFiles(directory=frontend_build, html=True), name="frontend")


@app.on_event("startup")
async def startup():
    await seed()


@app.on_event("shutdown")
async def shutdown():
    client.close()
