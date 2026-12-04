import hmac
import os
from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from core import db, iso

router = APIRouter(prefix="/api/print-bridge")


def authorize(token):
    expected = os.environ.get("PRINT_BRIDGE_TOKEN", "")
    if len(expected) < 32 or not token or not hmac.compare_digest(expected, token):
        raise HTTPException(401, "Print bridge is not authorized")


class HeartbeatIn(BaseModel):
    restaurant_id: str = Field(min_length=1, max_length=80)
    printers: List[str] = Field(default_factory=list, max_length=64)


class ClaimIn(BaseModel):
    restaurant_id: str = Field(min_length=1, max_length=80)


class ResultIn(BaseModel):
    job_id: str = Field(min_length=1, max_length=80)
    restaurant_id: str = Field(min_length=1, max_length=80)
    ok: bool
    error: str = Field(default="", max_length=300)


@router.post("/heartbeat")
async def heartbeat(body: HeartbeatIn, x_print_bridge_token: str = Header(default="")):
    authorize(x_print_bridge_token)
    restaurant = await db.restaurants.find_one({"id": body.restaurant_id}, {"_id": 0, "id": 1})
    if not restaurant:
        raise HTTPException(404, "Restaurant not found")
    printers = sorted({p.strip() for p in body.printers if p.strip()})
    await db.print_bridges.update_one({"restaurant_id": body.restaurant_id}, {"$set": {
        "restaurant_id": body.restaurant_id, "printers": printers, "last_seen": iso()}}, upsert=True)
    return {"ok": True}


@router.post("/claim")
async def claim(body: ClaimIn, x_print_bridge_token: str = Header(default="")):
    authorize(x_print_bridge_token)
    # Recover jobs stranded by a bridge restart after 60 seconds.
    stale_before = (datetime.now(timezone.utc).timestamp() - 60)
    jobs = [j async for j in db.print_jobs.find({"restaurant_id": body.restaurant_id, "status": "PRINTING"}, {"_id": 0}).limit(100)]
    for job in jobs:
        try:
            claimed = datetime.fromisoformat(job.get("claimed_at", "")).timestamp()
        except ValueError:
            claimed = 0
        if claimed < stale_before:
            await db.print_jobs.update_one({"id": job["id"], "status": "PRINTING"}, {"$set": {"status": "QUEUED"}})
    job = await db.print_jobs.find_one_and_update({"restaurant_id": body.restaurant_id, "status": "QUEUED"},
        {"$set": {"status": "PRINTING", "claimed_at": iso()}}, projection={"_id": 0})
    if not job:
        return {"job": None}
    return {"job": {"id": job["id"], "printer": job["printer"], "kind": job["kind"], "payload_b64": job["payload_b64"]}}


@router.post("/result")
async def result(body: ResultIn, x_print_bridge_token: str = Header(default="")):
    authorize(x_print_bridge_token)
    job = await db.print_jobs.find_one({"id": body.job_id, "restaurant_id": body.restaurant_id}, {"_id": 0})
    if not job:
        raise HTTPException(404, "Print job not found")
    await db.print_jobs.update_one({"id": body.job_id, "restaurant_id": body.restaurant_id}, {"$set": {
        "status": "PRINTED" if body.ok else "FAILED", "error": body.error, "finished_at": iso()}})
    if job.get("order_id"):
        await db.orders.update_one({"id": job["order_id"], "restaurant_id": body.restaurant_id}, {"$set": {
            "print_status": "PRINTED" if body.ok else "FAILED", "print_detail": body.error, "print_updated_at": iso()}})
    return {"ok": True}
