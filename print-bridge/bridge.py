"""Windows hotel-side spooler for the EC2 edition. Uses outbound HTTPS only."""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request


APP_URL = os.environ.get("AAHA_APP_URL", "").rstrip("/")
RESTAURANT_ID = os.environ.get("AAHA_RESTAURANT_ID", "")
TOKEN = os.environ.get("PRINT_BRIDGE_TOKEN", "")


def request(path, data=None):
    payload = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(APP_URL + path, data=payload, method="POST" if payload else "GET",
        headers={"Content-Type": "application/json", "X-Print-Bridge-Token": TOKEN})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


def printer_names():
    import win32print
    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    return sorted({p[2] for p in win32print.EnumPrinters(flags) if p[2]})


def print_raw(name, payload):
    import win32print
    handle = win32print.OpenPrinter(name)
    try:
        job = win32print.StartDocPrinter(handle, 1, ("Aaha Bhojanam thermal ticket", None, "RAW"))
        try:
            win32print.StartPagePrinter(handle)
            win32print.WritePrinter(handle, payload)
            win32print.EndPagePrinter(handle)
        finally:
            win32print.EndDocPrinter(handle)
    finally:
        win32print.ClosePrinter(handle)


def main():
    if not APP_URL.startswith("https://") or not RESTAURANT_ID or len(TOKEN) < 32:
        raise SystemExit("Set AAHA_APP_URL (https), AAHA_RESTAURANT_ID, and PRINT_BRIDGE_TOKEN before starting.")
    print("Aaha Bhojanam print bridge connected to", APP_URL)
    last_heartbeat = 0
    cached_printers = []
    while True:
        try:
            if time.monotonic() - last_heartbeat > 15:
                cached_printers = printer_names()
                request("/api/print-bridge/heartbeat", {"restaurant_id": RESTAURANT_ID, "printers": cached_printers})
                last_heartbeat = time.monotonic()
                print("Bridge online. Printers:", ", ".join(cached_printers) or "none")
            result = request("/api/print-bridge/claim", {"restaurant_id": RESTAURANT_ID})
            job = result.get("job")
            if not job:
                time.sleep(2)
                continue
            error = ""
            try:
                if job["printer"] not in cached_printers:
                    raise RuntimeError("The selected printer is no longer installed")
                print_raw(job["printer"], base64.b64decode(job["payload_b64"], validate=True))
                print("Printed", job["kind"], "job", job["id"])
                ok = True
            except Exception as exc:
                error, ok = str(exc)[:300], False
                print("Print failed:", error, file=sys.stderr)
            request("/api/print-bridge/result", {"restaurant_id": RESTAURANT_ID, "job_id": job["id"], "ok": ok, "error": error})
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print("Bridge connection/printing error:", exc, file=sys.stderr)
            last_heartbeat = 0
            time.sleep(5)


if __name__ == "__main__":
    main()
