from typing import List, Tuple
from .state import OrchestratorState
from ..tools import mapbox_api, weather, ortools_vrp, suppliers
from ..tools.route_api import get_best_route, sum_distance_km
import asyncio

async def supplier_node(state: OrchestratorState) -> OrchestratorState:
    st = state.model_copy(deep=True)
    sup = suppliers.get_supplier_status()
    st.logs.append(f"Suppliers: {[f'{k}:{v.stock}/{v.ready_eta_min}m' for k,v in sup.items()]}")
    # if an order requires supplier with 0 stock -> (demo) we keep it but note risk
    return st

async def routing_node(state: OrchestratorState) -> OrchestratorState:
    st = state.model_copy(deep=True)
    dur = await mapbox_api.distance_matrix(st.coords)
    plan = ortools_vrp.solve_vrp(
        time_matrix_min=dur,
        demands=st.demands,
        vehicle_capacities=st.vehicle_caps or [999],
        service_times_min=st.service_times,
        time_windows=st.time_windows or None,
        depot_index=0
    )
    st.plan = plan
    st.logs.append("Routing solved.")
    return st

async def weather_node(state: OrchestratorState) -> OrchestratorState:
    st = state.model_copy(deep=True)
    if not st.plan: return st
    depot = st.coords[0]
    base_time = int(st.plan.get('total_time_min', 0))
    adjusted = await weather.weather_buffer_minutes(depot[0], depot[1], base_time, 0.1)
    if adjusted>base_time:
        st.logs.append("Weather alert → adding 10% buffer.")
        st.plan['total_time_min'] = adjusted
    return st

async def cost_node(state: OrchestratorState, cost_per_km=30.0, penalty_late_per_min=5.0) -> OrchestratorState:
    st = state.model_copy(deep=True)
    # naive: convert total_time to cost; (distance unavailable from OR-Tools objective here)
    time_cost = st.plan.get('total_time_min',0)
    score = time_cost*penalty_late_per_min*0.1
    st.metrics = {'time_min': time_cost, 'distance_km': 0, 'on_time_pct': 100.0, 'cost_score': score}
    st.logs.append("Cost computed.")
    return st

async def exception_node(state: OrchestratorState) -> OrchestratorState:
    st = state.model_copy(deep=True)
    if st.incident:
        st.logs.append(f"Incident: {st.incident}")
        # demo: re-run routing later (loop handled by graph)
    return st

async def polyline_node(state):
    """
    Builds a route polyline (Mapbox → OSRM → haversine fallback),
    and polishes metrics:
      - distance_km (from API or haversine)
      - time_min     (drive + service)
      - on_time_pct  (ETA vs time windows)
    """
    st = state.model_copy(deep=True)
    coords: List[Tuple[float, float]] = st.coords  # [(lon,lat), depot first]

    if len(coords) < 2:
        st.plan = {"geojson": {"type": "FeatureCollection", "features": []}}
        st.metrics = {"distance_km": 0.0, "time_min": 0, "on_time_pct": 100, "cost_score": 0}
        st.logs.append("Polyline skipped: not enough points.")
        return st

    # 1) get route + distance + pure driving minutes
    gj, dist_km, drive_min, src = get_best_route(coords, mapbox_token=getattr(st, "mapbox_token", None) or None)

    # 2) add service minutes (skip depot index 0)
    service_min = 0
    try:
        service_min = sum(st.service_times[1:]) if getattr(st, "service_times", None) else 0
    except Exception:
        service_min = 0

    # 3) compute simple per-stop ETAs for on-time%
    def leg_lengths_km(cs: List[Tuple[float, float]]) -> List[float]:
        return [sum_distance_km([cs[i], cs[i+1]]) for i in range(len(cs)-1)]

    legs_km = leg_lengths_km(coords)
    total_leg_km = sum(legs_km) or 1e-9  # avoid div by zero
    # distribute driving minutes by distance share
    legs_min = [ (lk / total_leg_km) * drive_min for lk in legs_km ]

    # cumulative ETAs measured from t=0 at depot departure
    etas_min = []
    t = 0.0
    for i in range(1, len(coords)):
        # travel to stop i
        t += legs_min[i-1]
        # ETA to stop i before servicing
        etas_min.append(t)
        # add service at stop i (affects later ETAs)
        if i < len(coords):
            sm = 0
            try:
                sm = st.service_times[i] if st.service_times else 0
            except Exception:
                sm = 0
            t += sm

    # time windows align with coords (index 0 is depot)
    # mark a stop late if ETA exceeds its window end
    on_time_count = 0
    total_stops = len(coords) - 1
    late_details = []

    for i in range(1, len(coords)):
        win = st.time_windows[i] if getattr(st, "time_windows", None) else (0, 24*60)
        eta_i = etas_min[i-1]
        if eta_i <= win[1]:
            on_time_count += 1
        else:
            late_details.append(f"Stop#{i} ETA={int(round(eta_i))} > due={win[1]}")

    on_time_pct = 100.0 if total_stops == 0 else round(on_time_count * 100.0 / total_stops, 1)

    # 4) finalize metrics
    prev_cost = 0
    if getattr(st, "metrics", None) and isinstance(st.metrics, dict):
        prev_cost = st.metrics.get("cost_score", 0)

    st.plan = {"geojson": gj}
    st.metrics = {
        "distance_km": round(dist_km, 2),
        "time_min": int(round(drive_min + service_min)),
        "on_time_pct": on_time_pct,
        "cost_score": prev_cost,
    }

    msg = f"Polyline created via {src}. Distance≈{round(dist_km,2)} km; Travel≈{int(round(drive_min))} min."
    st.logs.append(msg)
    if late_details:
        st.logs.append("Late stops: " + ", ".join(late_details))

    return st

async def forecast_node(state):
    st = state.model_copy(deep=True)
    # demo: pretend average demand= len(st.coords)-1
    avg = max(0, len(st.coords)-1)
    if sum(st.vehicle_caps) < avg:
        st.logs.append("Forecast suggests higher demand → consider more vehicles.")
    return st
