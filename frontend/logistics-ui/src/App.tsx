import { useEffect, useRef, useState } from "react";
import Map from "./components/Map";
import { optimize, supplierStatus } from "./lib/api";

const depot = { lat: 12.9716, lon: 77.5946 };
//const depot = { lat: 15.3647, lon: 75.124 };

// Build a robust WS base that matches your host
const WS_BASE =
  (import.meta as any).env?.VITE_WS_URL ??
  `${location.protocol === "https:" ? "wss" : "ws"}://${
    location.hostname
  }:8000`;

export default function App() {
  const [geojson, setGeojson] = useState<any>({
    type: "FeatureCollection",
    features: [],
  });
  const [logs, setLogs] = useState<string[]>([]);
  const [metrics, setMetrics] = useState<any>({});
  const [wsConnected, setWsConnected] = useState(false);

  // show points locally (depot + anything user clicks)
  const [points, setPoints] = useState<Array<{ lat: number; lon: number }>>([
    { lat: depot.lat, lon: depot.lon },
  ]);

  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const url = `${WS_BASE}/ws/optimize`;
    console.log("Connecting WS →", url);
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      setWsConnected(true);
      console.log("WS connected");
    };

    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data.type === "optimize_result") {
          setGeojson(data.routes_geojson);
          setMetrics(data.metrics);
          setLogs(data.logs ?? []);
        }
      } catch (err) {
        console.error("WS message parse error:", err);
      }
    };

    ws.onclose = () => {
      console.warn("WS disconnected");
      setWsConnected(false);
      wsRef.current = null;
    };

    ws.onerror = (e) => {
      console.error("WS error:", e);
    };

    return () => ws.close();
  }, []);

  // ✅ REST button now uses current points as orders (excluding depot)
  async function onOptimizeOnce() {
    const orders = points.slice(1).map((p, i) => ({
      id: `R${i + 1}`,
      lat: p.lat,
      lon: p.lon,
      demand: 1,
      service_min: 5,
    }));

    const body = {
      orders,
      vehicles: [
        { id: "V1", start_lat: depot.lat, start_lon: depot.lon, capacity: 10 },
      ],
      constraints: {
        max_work_mins: 600,
        cost_per_km: 30,
        penalty_late_per_min: 5,
      },
    };

    try {
      const data = await optimize(body);
      setGeojson(data.routes_geojson);
      setMetrics(data.metrics);
      setLogs(data.logs);
    } catch (e) {
      console.error("Optimize failed", e);
    }
  }

  async function onSuppliers() {
    const s = await supplierStatus();
    alert(JSON.stringify(s, null, 2));
  }

  // add this helper under onSuppliers()
  async function onSimulateBreakdown() {
    await fetch(`${import.meta.env.VITE_API_URL}/incidents`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        vehicle_id: "V1",
        type: "breakdown",
        delay_min: 30,
      }),
    });
    // Re-plan right after incident (uses your current points)
    await onOptimizeOnce();
  }

  // Called when user clicks the map
  function onAddPoint(p: { lat: number; lon: number }) {
    console.log("Map click → sending add_order:", p);
    // show marker immediately
    setPoints((prev) => [...prev, p]);
    // notify backend via WS
    wsRef.current?.send(JSON.stringify({ type: "add_order", order: p }));
  }

  return (
    <div style={{ padding: 16 }}>
      <h2>Intelligent Logistics Orchestrator (Realtime MVP)</h2>

      <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
        <button onClick={onOptimizeOnce}>Optimize (REST)</button>
        <button onClick={onSuppliers}>Supplier Status</button>
        <button onClick={onSimulateBreakdown}>Simulate Breakdown</button>
        <span style={{ opacity: 0.7 }}>
          Tip: Click on the map to add a new delivery stop — route updates
          instantly!
        </span>
        <span
          title={wsConnected ? "WebSocket connected" : "WebSocket disconnected"}
          style={{
            width: 10,
            height: 10,
            borderRadius: "50%",
            background: wsConnected ? "#22c55e" : "#ef4444",
            display: "inline-block",
            marginLeft: 8,
          }}
        />
      </div>

      {/* Map receives onAdd handler and live points */}
      <Map geojson={geojson} points={points} onAdd={onAddPoint} />

      <div>
        <h3>Metrics</h3>
        <pre>{JSON.stringify(metrics, null, 2)}</pre>
        <h3>Logs</h3>
        <pre style={{ whiteSpace: "pre-wrap" }}>{logs.join("\n")}</pre>
      </div>
    </div>
  );
}
