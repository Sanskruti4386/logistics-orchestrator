from langgraph.graph import StateGraph, END
from .state import OrchestratorState
from .nodes import (
    supplier_node, routing_node, weather_node, cost_node,
    exception_node, polyline_node, forecast_node
)

def build_graph():
    g = StateGraph(OrchestratorState)

    g.add_node("supplier", supplier_node)
    g.add_node("forecast", forecast_node)
    g.add_node("routing", routing_node)
    g.add_node("weather", weather_node)
    g.add_node("cost", cost_node)
    g.add_node("exception", exception_node)
    g.add_node("polyline", polyline_node)

    # The correct pipeline order:
    g.set_entry_point("supplier")
    g.add_edge("supplier", "forecast")   # forecast MUST happen early
    g.add_edge("forecast", "routing")    # THEN routing
    g.add_edge("routing", "weather")
    g.add_edge("weather", "cost")
    g.add_edge("cost", "polyline")
    g.add_edge("polyline", END)

    return g.compile()
