import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, Clock, Printer, Volume2, VolumeX } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Switch } from "../../components/ui/switch";
import { VegMark, Empty, Spinner } from "../../components/shared";
import StaffShell from "../../components/StaffShell";
import { staffApi, errMsg } from "../../lib/api";
import { minsSince, slug } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";

const COLS = [
  { key: "new", title: "New", states: ["PLACED", "ACCEPTED"], tone: "border-t-amber-500" },
  { key: "prep", title: "Preparing", states: ["PREPARING"], tone: "border-t-orange-600" },
  { key: "ready", title: "Ready to serve", states: ["READY"], tone: "border-t-emerald-600" },
];

async function act(fn, after) {
  try {
    await fn();
    after();
  } catch (e) {
    toast.error(errMsg(e));
  }
}

function Ticket({ o, station, reload }) {
  const age = minsSince(o.created_at);
  const post = (url, body) => act(() => staffApi.post(url, body), reload);
  const printTicket = () => {
    const w = window.open("", "_blank", "width=420,height=640");
    if (!w) { toast.error("Allow pop-ups to print kitchen tickets"); return; }
    const esc = (value) => String(value ?? "").replace(/[&<>\"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" })[c]);
    const items = o.items.filter((ln) => !ln.voided && (!station || ln.station === station)).map((ln) => `
      <li><strong>${esc(ln.qty)} × ${esc(ln.name)}</strong>${ln.variant ? `<div>${esc(ln.variant.name)}</div>` : ""}${ln.addons?.length ? `<div>Add: ${ln.addons.map((a) => esc(a.name)).join(", ")}</div>` : ""}${ln.notes ? `<div class="note">NOTE: ${esc(ln.notes)}</div>` : ""}</li>`).join("");
    w.document.write(`<!doctype html><html><head><title>Kitchen order ${esc(o.order_no)}</title><style>body{font:16px Arial,sans-serif;margin:20px}h1{font-size:26px;margin:0}header{display:flex;justify-content:space-between;border-bottom:2px solid;padding-bottom:10px}.meta{margin:10px 0;font-size:13px}ul{padding-left:22px}li{padding:10px 0;border-bottom:1px dashed #777}.note{font-weight:bold;margin-top:4px}.foot{margin-top:16px;font-size:12px}@page{margin:8mm;size:auto}</style></head><body><header><h1>ORDER #${esc(o.order_no)}</h1><h1>TABLE ${esc(o.table_label)}</h1></header><div class="meta">${esc(new Date(o.created_at).toLocaleString())}${station ? ` · ${esc(station)}` : ""}</div><ul>${items}</ul><div class="foot">Kitchen copy · No prices</div><script>window.onload=()=>{window.print();window.onafterprint=()=>window.close()}</script></body></html>`);
    w.document.close();
  };
  return (
    <div className={`bg-white rounded-xl border shadow-sm p-3 ${o.delayed ? "border-orange-500" : "border-stone-200"}`} data-testid={`kitchen-ticket-${o.order_no}`}>
      <div className="flex items-center justify-between">
        <span className="font-display text-xl font-extrabold">#{o.order_no}</span>
        <span className="font-display font-bold text-lg bg-stone-900 text-white rounded-md px-2">{o.table_label}</span>
      </div>
      <div className="flex items-center gap-2 text-xs text-stone-500 mt-0.5">
        <Clock className="h-3 w-3" /><span className="num">{age}m ago</span>
        {o.eta && <span>· ETA {o.eta.min}–{o.eta.max}m</span>}
        {o.delayed && <span className="text-orange-700 font-bold flex items-center gap-0.5"><AlertTriangle className="h-3 w-3" />LATE</span>}
        <span className="ml-auto">{o.status}</span>
      </div>
      <ul className="mt-2 space-y-1.5">
        {o.items.filter((ln) => !ln.voided).map((ln) => {
          const dim = station && ln.station !== station;
          return (
            <li key={ln.line_id} className={`flex items-start justify-between gap-2 ${dim ? "opacity-35" : ""}`} data-testid={`kitchen-line-${ln.line_id}`}>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5"><VegMark veg={ln.is_veg} size={11} /><span className="font-semibold"><span className="num">{ln.qty}×</span> {ln.name}</span></div>
                {(ln.variant || ln.addons.length > 0) && <p className="text-xs text-stone-600 pl-4">{[ln.variant?.name, ...ln.addons.map((a) => "+" + a.name)].filter(Boolean).join(" · ")}</p>}
                {ln.notes && <p className="text-xs text-amber-800 font-semibold pl-4">⚑ {ln.notes}</p>}
                {ln.unavailable_flag && <p className="text-xs text-rose-700 font-bold pl-4">UNAVAILABLE — waiting for waiter</p>}
              </div>
              {o.status !== "READY" && !ln.unavailable_flag && !dim && (
                ln.status === "READY" ? <span className="text-[10px] font-bold text-emerald-700">DONE</span> :
                <button className="text-[11px] font-bold border rounded px-1.5 py-0.5 hover:bg-amber-50 shrink-0" data-testid={`kitchen-line-advance-${ln.line_id}`}
                  onClick={() => post(`/kitchen/orders/${o.id}/lines/${ln.line_id}/status`, { status: ln.status === "PENDING" ? "PREPARING" : "READY" })}>
                  {ln.status === "PENDING" ? "Start" : "Done"}
                </button>
              )}
            </li>
          );
        })}
      </ul>
      <div className="flex flex-wrap gap-1.5 mt-3">
        <Button size="sm" variant="outline" onClick={printTicket} data-testid={`kitchen-ticket-print-button-${o.order_no}`}><Printer className="h-4 w-4 mr-1" /> Print ticket</Button>
        {o.status === "PLACED" && <Button size="sm" className="bg-stone-900" onClick={() => post(`/kitchen/orders/${o.id}/status`, { status: "ACCEPTED" })} data-testid={`kitchen-ticket-accept-button-${o.order_no}`}>Accept</Button>}
        {["PLACED", "ACCEPTED"].includes(o.status) && <Button size="sm" className="bg-orange-600 hover:bg-orange-700" onClick={() => post(`/kitchen/orders/${o.id}/status`, { status: "PREPARING" })} data-testid={`kitchen-ticket-start-button-${o.order_no}`}>Start all</Button>}
        {["ACCEPTED", "PREPARING"].includes(o.status) && <Button size="sm" className="bg-emerald-700 hover:bg-emerald-800" onClick={() => post(`/kitchen/orders/${o.id}/status`, { status: "READY" })} data-testid={`kitchen-ticket-ready-button-${o.order_no}`}>Mark ready</Button>}
        {o.status !== "READY" && <Button size="sm" variant="outline" onClick={() => post(`/kitchen/orders/${o.id}/delay`, { minutes: 5, note: "Kitchen busy" })} data-testid={`kitchen-ticket-delay-button-${o.order_no}`}>+5 min</Button>}
        {o.status === "READY" && <span className="text-xs text-emerald-800 font-semibold">Waiting for waiter pickup</span>}
      </div>
    </div>
  );
}

function Availability() {
  const q = usePoll(() => staffApi.get("/kitchen/items").then((r) => r.data), 15000);
  const toggle = (it, v) => act(async () => {
    const { data } = await staffApi.post(`/kitchen/items/${it.id}/availability`, { available: v, reason: v ? "Restocked" : "Marked unavailable by kitchen" });
    toast.success(`${it.name} ${v ? "available" : "unavailable"}${data.affected_orders ? ` · ${data.affected_orders} open order(s) flagged for waiter` : ""}`);
  }, q.reload);
  if (!q.data) return <Spinner />;
  return (
    <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2" data-testid="kitchen-availability-list">
      {q.data.map((it) => (
        <label key={it.id} className={`flex items-center justify-between bg-white border rounded-lg px-3 py-2.5 ${it.available ? "" : "bg-rose-50 border-rose-200"}`}>
          <span className="flex items-center gap-2"><VegMark veg={it.is_veg} size={12} /><span className="font-medium">{it.name}</span><span className="text-xs text-stone-400">{it.category}</span></span>
          <Switch checked={it.available} onCheckedChange={(v) => toggle(it, v)} data-testid={`kitchen-availability-switch-${slug(it.name)}`} />
        </label>
      ))}
    </div>
  );
}

function chime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [0, 0.18].forEach((t, i) => {
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.frequency.value = i ? 1046 : 784;
      g.gain.setValueAtTime(0.25, ctx.currentTime + t);
      g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + t + 0.35);
      o.connect(g).connect(ctx.destination);
      o.start(ctx.currentTime + t);
      o.stop(ctx.currentTime + t + 0.4);
    });
  } catch {
    /* audio unavailable */
  }
}

function useNewOrderAlert(orders, sound) {
  const seen = useRef(null);
  useEffect(() => {
    if (!orders) return;
    const ids = new Set(orders.map((o) => o.id));
    if (seen.current && orders.some((o) => !seen.current.has(o.id) && o.status === "PLACED")) {
      if (sound) chime();
      toast("New order received");
    }
    seen.current = ids;
  }, [orders, sound]);
}

export default function KitchenApp() {
  const [station, setStation] = useState("");
  const [tab, setTab] = useState("queue");
  const [sound, setSound] = useState(true);
  const q = usePoll(() => staffApi.get("/kitchen/orders", { params: station ? { station } : {} }).then((r) => r.data), 4000, station);
  useNewOrderAlert(q.data?.orders, sound);
  return (
    <StaffShell right={<button onClick={() => setSound((s) => !s)} className="p-2 rounded-full hover:bg-amber-100" title={sound ? "Mute new-order sound" : "Unmute"} data-testid="kitchen-sound-toggle">{sound ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4 text-stone-400" />}</button>}>
      <div className="p-4 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-bold tracking-tight mr-3">Kitchen</h1>
          {[["queue", "Live queue"], ["avail", "Item availability"]].map(([k, l]) => (
            <button key={k} onClick={() => setTab(k)} className={`px-3 py-1.5 rounded-full text-sm ${tab === k ? "bg-stone-900 text-white" : "bg-white border"}`} data-testid={`kitchen-tab-${k}`}>{l}</button>
          ))}
          {tab === "queue" && (
            <div className="flex gap-1 ml-auto scroll-x" data-testid="kitchen-station-filter">
              {["", ...(q.data?.stations || [])].map((s) => (
                <button key={s || "all"} onClick={() => setStation(s)} className={`px-3 py-1 rounded-full text-xs font-semibold uppercase tracking-wider ${station === s ? "bg-amber-600 text-white" : "bg-amber-100 text-amber-900"}`} data-testid={`kitchen-station-${s || "all"}`}>{s || "All stations"}</button>
              ))}
            </div>
          )}
        </div>
        {tab === "avail" ? <Availability /> : !q.data ? <Spinner /> : q.data.mode === "printer" ? (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-5 text-sm text-stone-700" data-testid="kitchen-printer-mode-notice">
            Kitchen tickets print to the configured {q.data.kitchen_printer_width || "80"} mm roll printer on the manager computer. Check it for new orders.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {COLS.map((c) => {
              const list = q.data.orders.filter((o) => c.states.includes(o.status));
              return (
                <section key={c.key} className={`bg-stone-100/70 rounded-2xl border-t-4 ${c.tone} p-3 min-h-[300px]`} data-testid={`kitchen-column-${c.key}`}>
                  <p className="font-display font-bold mb-3">{c.title} <span className="num text-stone-500">({list.length})</span></p>
                  <div className="space-y-3">
                    {list.map((o) => <Ticket key={o.id} o={o} station={station} reload={q.reload} />)}
                    {!list.length && <Empty title="Nothing here" testid={`kitchen-empty-${c.key}`} />}
                  </div>
                </section>
              );
            })}
          </div>
        )}
      </div>
    </StaffShell>
  );
}
