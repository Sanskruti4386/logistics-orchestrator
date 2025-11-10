import os
import asyncio
import json
import itertools
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic_settings import BaseSettings, SettingsConfigDict

from .models.schemas import OptimizeRequest, OptimizeResponse, Incident
from .agents.graph import build_graph
from .agents.state import OrchestratorState
from .tools.suppliers import get_supplier_status


# =========================
# Settings
# =========================
class Settings(BaseSettings):
    MAPBOX_TOKEN: str = ""
    OPENWEATHER_KEY: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

# =========================
# App + CORS
# =========================
app = FastAPI(title="Intelligent Logistics Orchestrator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# Orchestration graph
# =========================
graph = build_graph()

# =========================
# Realtime demo state (in-memory)
# =========================
clients: set[WebSocket] = set()
_order_id = itertools.count(1)  # used for auto IDs if not provided

depot_default = {"lat": 12.9716, "lon": 77.5946}
vehicles_default = [{
    "id": "V1",
    "start_lat": depot_default["lat"],
    "start_lon": depot_default["lon"],
    "capacity": 10
}]
#vehicles_default = [{"id": "V1", "start_lat": 15.3647, "start_lon": 75.1240, "capacity": 10}]

constraints_default = {"max_work_mins": 600, "cost_per_km": 30, "penalty_late_per_min": 5}

# start with your 3 sample orders
orders_state = [
    {"id": "O1", "lat": 12.982, "lon": 77.595, "service_min": 5, "demand": 1},
    {"id": "O2", "lat": 12.975, "lon": 77.605, "service_min": 5, "demand": 1},
    {"id": "O3", "lat": 12.965, "lon": 77.600, "service_min": 5, "demand": 1},
]

INCIDENT_LOGS: list[str] = []
# =========================
# Helper: compute optimization (reused by REST + WebSocket)
# =========================
async def _compute_optimize(orders: list, vehicles: list, constraints: dict):
    depot = (vehicles[0]["start_lon"], vehicles[0]["start_lat"])
    coords = [depot] + [(o["lon"], o["lat"]) for o in orders]
    demands = [0] + [o.get("demand", 1) for o in orders]
    service = [0] + [o.get("service_min", 5) for o in orders]

    # ✅ NEW TIME WINDOW CODE HERE ↓↓↓
    def parse_hhmm(s, default_min):
        if not s:
            return default_min
        try:
            h, m = map(int, s.split(":"))
            return h * 60 + m
        except:
            return default_min

    def to_window(o):
        start = parse_hhmm(o.get("ready_time"), 0)
        end   = parse_hhmm(o.get("due_time"), 24 * 60)
        if end < start:
            end = 24 * 60
        return (start, end)

    windows = [(0, 24 * 60)] + [to_window(o) for o in orders]
    # ✅ END NEW CODE

    state = OrchestratorState(
        coords=coords,
        demands=demands,
        service_times=service,
        time_windows=windows,
        vehicle_caps=[v.get("capacity", 10) for v in vehicles],
        logs=[]
    )

    final = await graph.ainvoke(state)

    geojson = final.get("plan",{}).get("geojson",{"type":"FeatureCollection","features":[]})
    metrics = final.get("metrics",{"distance_km":0,"time_min":0,"on_time_pct":100,"cost_score":0})
    logs = final.get("logs",[])

    # Fallback if planner returns no features
    if not geojson.get("features"):
        ring = coords + [coords[0]] if len(coords) > 1 else coords
        geojson = {
            "type":"FeatureCollection",
            "features":[{
                "type":"Feature",
                "geometry":{"type":"LineString","coordinates":ring},  # (lon,lat)
                "properties":{"vehicle":"V1","source":"fallback"}
            }]}
        logs.append("Fallback polyline created.")

    # <-- add incident notes here
    if INCIDENT_LOGS:
        logs.extend(INCIDENT_LOGS)
        INCIDENT_LOGS.clear()

    return {"routes_geojson":geojson,"metrics":metrics,"logs":logs}

# =========================
# REST Endpoints
# =========================
@app.get("/")
async def root():
    return {"message": "Backend is running. Visit /docs for API."}


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/suppliers/status")
async def suppliers_status():
    return {k: v.model_dump() for k, v in get_supplier_status().items()}


@app.post("/optimize", response_model=OptimizeResponse)
async def optimize(payload: OptimizeRequest):
    """
    REST optimization endpoint — now a thin wrapper that calls the helper.
    """
    result = await _compute_optimize(
        orders=[o.model_dump() for o in payload.orders],
        vehicles=[v.model_dump() for v in payload.vehicles],
        constraints=payload.constraints.model_dump()
        if hasattr(payload.constraints, "model_dump")
        else dict(payload.constraints),
    )
    return OptimizeResponse(**result)


@app.post("/incidents")
async def incidents(incident: Incident):
    note = f"Incident: vehicle={incident.vehicle_id}, type={incident.type}, delay_min={incident.delay_min}"
    INCIDENT_LOGS.append(note)   # will be included in next optimize result
    return {"ack": True, "incident": incident}



@app.get("/debug/env")
async def debug_env():
    return {
        "MAPBOX_TOKEN": (settings.MAPBOX_TOKEN[:10] + "...")
        if settings.MAPBOX_TOKEN
        else "Not set",
        "OPENWEATHER_KEY": (settings.OPENWEATHER_KEY[:10] + "...")
        if settings.OPENWEATHER_KEY
        else "Not set",
    }


# =========================
# WebSocket for realtime route updates
# =========================
async def _broadcast(message: dict):
    dead = []
    for ws in clients:
        try:
            await ws.send_text(json.dumps(message))
        except Exception:
            dead.append(ws)
    for d in dead:
        clients.discard(d)


@app.websocket("/ws/optimize")
async def ws_optimize(ws: WebSocket):
    """
    WebSocket protocol:
      - On connect: server sends current plan as {"type":"optimize_result", ...}
      - Client can send:
         {"type":"add_order","order":{"lat":<float>,"lon":<float>,"service_min":5,"demand":1}}
         {"type":"reset_orders"}
    Server recomputes and broadcasts {"type":"optimize_result", routes_geojson, metrics, logs}
    """
    await ws.accept()
    clients.add(ws)
    try:
        # send initial plan
        initial = await _compute_optimize(orders_state, vehicles_default, constraints_default)
        await ws.send_text(json.dumps({"type": "optimize_result", **initial}))

        while True:
            msg = await ws.receive_text()
            data = json.loads(msg)

            if data.get("type") == "add_order":
                o = data.get("order", {})
                new_id = o.get("id") or f"O{next(_order_id)+3}"  # continue after O3
                orders_state.append({
                    "id": new_id,
                    "lat": float(o["lat"]),
                    "lon": float(o["lon"]),
                    "service_min": int(o.get("service_min", 5)),
                    "demand": int(o.get("demand", 1)),
                })
                result = await _compute_optimize(orders_state, vehicles_default, constraints_default)
                await _broadcast({"type": "optimize_result", **result})

            elif data.get("type") == "reset_orders":
                orders_state.clear()
                orders_state.extend([
                    {"id": "O1", "lat": 12.982, "lon": 77.595, "service_min": 5, "demand": 1},
                    {"id": "O2", "lat": 12.975, "lon": 77.605, "service_min": 5, "demand": 1},
                    {"id": "O3", "lat": 12.965, "lon": 77.600, "service_min": 5, "demand": 1},
                ])
                result = await _compute_optimize(orders_state, vehicles_default, constraints_default)
                await ws.send_text(json.dumps({"type": "optimize_result", **result}))
    except WebSocketDisconnect:
        clients.discard(ws)
