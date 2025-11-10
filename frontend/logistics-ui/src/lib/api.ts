import axios from "axios";
const BASE = import.meta.env.VITE_API_URL;

export async function optimize(body: any) {
  const { data } = await axios.post(`${BASE}/optimize`, body);
  return data;
}

export async function supplierStatus() {
  const { data } = await axios.get(`${BASE}/suppliers/status`);
  return data;
}
