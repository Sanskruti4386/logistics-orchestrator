from pydantic import BaseModel, Field
from typing import List, Optional, Dict

class Order(BaseModel):
    id: str
    lat: float
    lon: float
    ready_time: Optional[str] = None  # "HH:MM"
    due_time: Optional[str] = None    # "HH:MM"
    service_min: int = 5
    demand: int = 1
    supplier_id: Optional[str] = None

class Vehicle(BaseModel):
    id: str
    start_lat: float
    start_lon: float
    capacity: int = 999
    start_time: Optional[str] = "08:00"
    end_time: Optional[str] = "20:00"

class OptimizeConstraints(BaseModel):
    max_work_mins: int = 600
    cost_per_km: float = 30.0
    penalty_late_per_min: float = 5.0
    weather_buffer_perc: float = 0.1

class OptimizeRequest(BaseModel):
    orders: List[Order]
    vehicles: List[Vehicle]
    constraints: OptimizeConstraints = OptimizeConstraints()

class RouteMetrics(BaseModel):
    distance_km: float
    time_min: int
    on_time_pct: float
    cost_score: float

class OptimizeResponse(BaseModel):
    routes_geojson: Dict
    metrics: RouteMetrics
    logs: List[str]

class Incident(BaseModel):
    vehicle_id: str
    type: str  # "breakdown" | "delay"
    delay_min: int = 0

class Supplier(BaseModel):
    id: str
    stock: int
    ready_eta_min: int
    location: tuple[float, float] | None = None
