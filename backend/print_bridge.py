"""Queue thermal print jobs for the hotel-side Windows bridge."""
import base64
from datetime import datetime, timezone
from kitchen_print import bill_ticket, kitchen_test_ticket, kitchen_ticket, bill_test_ticket
from core import db, iso, new_id


async def bridge_status(restaurant_id):
    doc = await db.print_bridges.find_one({"restaurant_id": restaurant_id}, {"_id": 0})
    if not doc:
        return {"connected": False, "printers": [], "last_seen": None}
    try:
        last = datetime.fromisoformat(doc["last_seen"])
        connected = (datetime.now(timezone.utc) - last.astimezone(timezone.utc)).total_seconds() < 45
    except (KeyError, ValueError):
        connected = False
    return {"connected": connected, "printers": doc.get("printers", []), "last_seen": doc.get("last_seen")}


async def queue_payload(restaurant_id, printer, payload, kind):
    status = await bridge_status(restaurant_id)
    if not status["connected"]:
        raise RuntimeError("The hotel print bridge is offline. Start it on the manager computer and try again.")
    if printer not in status["printers"]:
        raise RuntimeError("Selected printer is not available through the hotel print bridge")
    job = {"id": new_id(), "restaurant_id": restaurant_id, "printer": printer, "kind": kind,
           "payload_b64": base64.b64encode(payload).decode("ascii"), "status": "QUEUED", "created_at": iso()}
    await db.print_jobs.insert_one(job)
    return {"ok": True, "job_id": job["id"]}


async def queue_kitchen(restaurant_id, printer, order, width):
    queued = await queue_payload(restaurant_id, printer, kitchen_ticket(order, int(width)), "kitchen")
    await db.print_jobs.update_one({"id": queued["job_id"]}, {"$set": {"order_id": order["id"]}})
    return queued


async def queue_kitchen_test(restaurant_id, printer, width):
    return await queue_payload(restaurant_id, printer, kitchen_test_ticket(58 if width == "58" else 80), "kitchen-test")


async def queue_bill_test(restaurant_id, printer, width):
    return await queue_payload(restaurant_id, printer, bill_test_ticket(width), "bill-test")


async def queue_bill(restaurant_id, printer, bill, restaurant, width):
    return await queue_payload(restaurant_id, printer, bill_ticket(bill, restaurant, int(width)), "bill")
