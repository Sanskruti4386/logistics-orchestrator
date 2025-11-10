import React, { useEffect, useRef } from "react";
import mapboxgl from "mapbox-gl";
mapboxgl.accessToken = import.meta.env.VITE_MAPBOX_TOKEN as string;

type Props = {
  geojson: any;
  points: { lat: number; lon: number }[];
  onAdd?: (p: { lat: number; lon: number }) => void;
};

export default function Map({ geojson, points, onAdd }: Props) {
  const mapRef = useRef<HTMLDivElement | null>(null);
  const mapObj = useRef<mapboxgl.Map | null>(null);

  // ---------- helpers ----------
  const unwrapGeometry = (geom: any) => {
    if (geom?.type === "Feature" && geom?.geometry) return geom.geometry;
    return geom;
  };

  // IMPORTANT:
  // If backend provided properties.source ("mapbox" | "osrm" | "haversine"),
  // its coordinates are already [lon,lat] — do NOT swap.
  // For everything else, we just unwrap; we do NOT auto-swap anymore.
  const normalize = (gj: any) => {
    if (!gj?.features) return gj;

    const src = gj.features?.[0]?.properties?.source;
    if (src === "mapbox" || src === "osrm" || src === "haversine") {
      return gj; // already [lon,lat]
    }

    // Legacy case: unwrap nested geometry only (no coordinate swapping)
    return {
      ...gj,
      features: gj.features.map((f: any) => ({
        ...f,
        geometry: unwrapGeometry(f.geometry),
      })),
    };
  };

  // ---------- map init ----------
  useEffect(() => {
    if (mapObj.current) return;

    const map = new mapboxgl.Map({
      container: mapRef.current!,
      style: "mapbox://styles/mapbox/streets-v12",
      center: [points[0]?.lon || 77.5946, points[0]?.lat || 12.9716],
      zoom: 12,
    });
    mapObj.current = map;

    map.on("load", () => {
      // Route layer
      map.addSource("route", {
        type: "geojson",
        data: normalize(geojson) || { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "route-line",
        type: "line",
        source: "route",
        paint: { "line-width": 4, "line-color": "#0074D9" },
      });

      // Stops layer
      map.addSource("stops", {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: points.map((p) => ({
            type: "Feature",
            geometry: { type: "Point", coordinates: [p.lon, p.lat] },
          })),
        },
      });
      map.addLayer({
        id: "stops-circle",
        type: "circle",
        source: "stops",
        paint: { "circle-radius": 6, "circle-color": "#FF4136" },
      });
    });

    // Click → bubble up
    map.on("click", (e) => {
      if (typeof onAdd === "function")
        onAdd({ lat: e.lngLat.lat, lon: e.lngLat.lng });
    });

    // pointer nicety
    map.on("mouseenter", "stops-circle", () => {
      map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", "stops-circle", () => {
      map.getCanvas().style.cursor = "";
    });
  }, []);

  // ---------- react to route updates ----------
  useEffect(() => {
    if (!mapObj.current || !geojson) return;
    const src = mapObj.current.getSource("route") as mapboxgl.GeoJSONSource;
    const data = normalize(geojson);
    src?.setData(data);

    // auto-fit to the route if we have line coords
    const feat = data?.features?.[0];
    const geom = feat?.geometry;
    let coords: [number, number][] | undefined;

    if (geom?.type === "LineString") {
      coords = geom.coordinates as [number, number][];
    } else if (
      geom?.type === "MultiLineString" &&
      Array.isArray(geom.coordinates)
    ) {
      coords = (geom.coordinates as [number, number][][]).flat();
    }

    if (Array.isArray(coords) && coords.length > 1) {
      const b = coords.reduce(
        (bounds: mapboxgl.LngLatBounds, c) => bounds.extend(c),
        new mapboxgl.LngLatBounds(coords[0], coords[0])
      );
      mapObj.current.fitBounds(b, { padding: 50, maxZoom: 15, duration: 600 });
    }
  }, [geojson]);

  // ---------- react to point (marker) updates ----------
  useEffect(() => {
    if (!mapObj.current) return;
    const src = mapObj.current.getSource("stops") as mapboxgl.GeoJSONSource;
    if (!src) return;
    src.setData({
      type: "FeatureCollection",
      features: points.map((p) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [p.lon, p.lat] },
      })),
    });
  }, [points]);

  return <div ref={mapRef} style={{ width: "100%", height: "70vh" }} />;
}
