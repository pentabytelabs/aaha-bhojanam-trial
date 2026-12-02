from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

import os  # noqa: E402
import logging  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402
from core import client, APP_ENV  # noqa: E402
from seed import seed  # noqa: E402
import routes_public  # noqa: E402
import routes_staff  # noqa: E402
import routes_manage  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
app = FastAPI(title="AahaBhojanam API")
app.include_router(routes_public.router)
app.include_router(routes_staff.router)
app.include_router(routes_manage.router)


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


@app.on_event("startup")
async def startup():
    await seed()


@app.on_event("shutdown")
async def shutdown():
    client.close()
