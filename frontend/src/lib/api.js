import axios from "axios";

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
export const STAFF_TOKEN = "aaha_staff_token";

export const staffApi = axios.create({ baseURL: API });
staffApi.interceptors.request.use((c) => {
  const t = localStorage.getItem(STAFF_TOKEN);
  if (t) c.headers.Authorization = `Bearer ${t}`;
  return c;
});
staffApi.interceptors.response.use(
  (r) => r,
  (e) => {
    if (e.response?.status === 401 && !e.config.url.includes("/auth/login")) {
      localStorage.removeItem(STAFF_TOKEN);
      if (!window.location.pathname.startsWith("/login")) window.location.href = "/login";
    }
    return Promise.reject(e);
  }
);

export const customerApi = (token) =>
  axios.create({ baseURL: API, headers: token ? { Authorization: `Bearer ${token}` } : {} });

export function errMsg(e) {
  const d = e?.response?.data?.detail;
  if (d == null) return e?.message || "Something went wrong. Please try again.";
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => x?.msg || JSON.stringify(x)).join(" ");
  return d.msg || String(d);
}

export const newKey = () =>
  (window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random()}`).replace(/-/g, "");

export async function downloadFile(client, url, filename) {
  const r = await client.get(url, { responseType: "blob" });
  const href = URL.createObjectURL(r.data);
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 5000);
}

export async function viewPdf(client, url) {
  const tab = window.open("about:blank", "_blank");
  if (!tab) throw new Error("Allow pop-ups to open the bill PDF");
  try {
    tab.document.title = "Loading bill PDF…";
    const r = await client.get(url, { responseType: "blob" });
    const href = URL.createObjectURL(new Blob([r.data], { type: "application/pdf" }));
    tab.location.href = href;
    setTimeout(() => URL.revokeObjectURL(href), 10 * 60 * 1000);
  } catch (e) {
    tab.close();
    throw e;
  }
}

export async function printBill(client, billId) {
  return client.post(`/staff/bills/${billId}/print`);
}
