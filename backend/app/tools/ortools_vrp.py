from typing import List, Tuple, Dict
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

def solve_vrp(time_matrix_min: List[List[float]],
              demands: List[int],
              vehicle_capacities: List[int],
              service_times_min: List[int],
              time_windows: List[Tuple[int,int]] | None,
              depot_index: int = 0) -> Dict:
    """
    Returns { 'assignments': {vehicle_id: [indices...]}, 'total_time_min': int }
    indices refer to the index in the input coordinate list (0=depot).
    """
    n = len(time_matrix_min)
    manager = pywrapcp.RoutingIndexManager(n, len(vehicle_capacities), depot_index)
    routing = pywrapcp.RoutingModel(manager)

    def travel_time(from_index, to_index):
        i = manager.IndexToNode(from_index); j = manager.IndexToNode(to_index)
        return int(time_matrix_min[i][j])

    transit_cb = routing.RegisterTransitCallback(travel_time)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_cb)
    routing.AddDimension(transit_cb, 30,  # wait slack
                         24*60,            # max per vehicle
                         False, "Time")
    time_dim = routing.GetDimensionOrDie("Time")

    # capacities
    if demands:
        def demand_cb(index):
            node = manager.IndexToNode(index)
            return int(demands[node])
        demand_i = routing.RegisterUnaryTransitCallback(demand_cb)
        routing.AddDimensionWithVehicleCapacity(demand_i, 0, vehicle_capacities, True, "Capacity")

    # service times + time windows
    if service_times_min:
        for node in range(1, n):
            index = manager.NodeToIndex(node)
            time_dim.SlackVar(index).SetValue(int(service_times_min[node]))
    if time_windows:
        for node, (start, end) in enumerate(time_windows):
            index = manager.NodeToIndex(node)
            time_dim.CumulVar(index).SetRange(start, end)

    # search params
    params = pywrapcp.DefaultRoutingSearchParameters()
    params.time_limit.FromSeconds(5)
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC

    solution = routing.SolveWithParameters(params)
    if not solution: return {'assignments': {}, 'total_time_min': 0}

    assignments={}; total_time=0
    for v in range(len(vehicle_capacities)):
        idx = routing.Start(v); route=[]
        while not routing.IsEnd(idx):
            route.append(manager.IndexToNode(idx))
            idx = solution.Value(routing.NextVar(idx))
        route.append(manager.IndexToNode(idx))
        assignments[f"V{v+1}"]=route
    total_time = sum(solution.ObjectiveValue() for _ in [0])  # proxy
    return {'assignments':assignments,'total_time_min':total_time}
