import os, time, uuid, urllib.error, urllib.request
BASE_URL = os.getenv("AGENT_URL", "http://127.0.0.1:8001")
TRACE_ID = uuid.uuid4().hex
def probe(path: str) -> str:
    req = urllib.request.Request(f"{BASE_URL}{path}", headers={"X-Trace-Id": TRACE_ID}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return f"{path} -> {r.status}"
    except urllib.error.HTTPError as e:
        return f"{path} -> HTTP {e.code}"
    except Exception as e:
        return f"{path} -> ERR {type(e).__name__}"
print("trace_id=", TRACE_ID)
for i in range(5):
    print(i, probe("/health"))
    time.sleep(0.5)
