# app/agents/state.py
from typing import List, Tuple, Optional
from pydantic import BaseModel

class OrchestratorState(BaseModel):
    coords: List[Tuple[float, float]]          # (lon, lat)
    demands: List[int]
    service_times: List[int]
    time_windows: List[Tuple[int, int]]
    vehicle_caps: List[int]
    logs: List[str] = []
    plan: dict | None = None
    metrics: dict | None = None
    # 👇 add this
    mapbox_token: Optional[str] = None
