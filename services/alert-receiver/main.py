from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request, status

app = FastAPI(title="Alert Receiver", version="1.0.0")

received_alerts: list[dict[str, Any]] = []


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "alert-receiver", "timestamp": datetime.utcnow().isoformat()}


@app.post("/alerts", status_code=status.HTTP_202_ACCEPTED)
async def receive_alerts(request: Request) -> dict[str, Any]:
    payload = await request.json()
    alerts = payload.get("alerts", [])
    received_alerts.append(
        {
            "received_at": datetime.utcnow().isoformat(),
            "group_key": payload.get("groupKey"),
            "status": payload.get("status"),
            "alerts": alerts,
        }
    )

    print(
        f"Received alert batch: status={payload.get('status')} count={len(alerts)} "
        f"groupKey={payload.get('groupKey')}"
    )

    return {"accepted": True, "count": len(alerts)}


@app.get("/alerts")
def list_alerts() -> dict[str, Any]:
    return {"count": len(received_alerts), "items": received_alerts[-20:]}
