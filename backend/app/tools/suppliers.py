from typing import Dict
from ..models.schemas import Supplier

# simple in-memory supplier state
SUPPLIERS: Dict[str,Supplier] = {
    "S1": Supplier(id="S1", stock=500, ready_eta_min=30, location=(12.9716,77.5946)),
    "S2": Supplier(id="S2", stock=0,   ready_eta_min=180, location=(12.98,77.6)),
}

def get_supplier_status() -> Dict[str, Supplier]:
    return SUPPLIERS
