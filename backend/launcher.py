import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

backend = Path(__file__).parent
config = Path(os.environ.get("AAHA_CONFIG_PATH", backend / ".env"))
load_dotenv(config)
data_dir = Path(os.environ.get("AAHA_DATA_DIR", backend / "data"))
data_dir.mkdir(parents=True, exist_ok=True)
os.chdir(backend)
sys.path.insert(0, str(backend))

import uvicorn
from server import app

PORT = int(os.environ.get("PORT", "8765"))

def local_ip():
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("192.0.2.1", 1))
        ip = sock.getsockname()[0]
        sock.close()
        return ip if not ip.startswith("127.") else "127.0.0.1"
    except OSError:
        return "127.0.0.1"

def serve():
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")

if __name__ == "__main__":
    log_file = open(data_dir / "server.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = log_file
    sys.stderr = log_file
    ip = os.environ.get("AAHA_LAN_IP") or local_ip()
    url = f"http://{ip}:{PORT}/"
    (data_dir / "app-url.txt").write_text(url, encoding="utf-8")
    (data_dir / "server.pid").write_text(str(os.getpid()), encoding="utf-8")
    thread = threading.Thread(target=serve, name="aaha-api", daemon=True)
    thread.start()
    for _ in range(100):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=1):
                break
        except Exception:
            time.sleep(0.25)
    else:
        raise RuntimeError(f"Aaha Bhojanam did not start on port {PORT}; see {data_dir / 'server.log'}")
    thread.join()
