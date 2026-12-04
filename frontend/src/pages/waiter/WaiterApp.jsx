import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ArrowLeft, BellRing, UserPlus } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../../components/ui/dialog";
import { Empty, Spinner } from "../../components/shared";
import StaffShell from "../../components/StaffShell";
import { staffApi, errMsg } from "../../lib/api";
import { inr0, REQUEST_LABEL, minsSince } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";
import { useAuth } from "../../context/AuthContext";
import SessionPanel from "./SessionPanel";

function TableCard({ t, selected, onClick }) {
  const reqs = t.sessions.flatMap((s) => s.requests);
  const ready = t.sessions.some((s) => s.order_counts.READY);
  const delayed = t.sessions.some((s) => s.delayed);
  const flagged = t.sessions.some((s) => s.flagged);
  const total = t.sessions.reduce((a, s) => a + s.outstanding, 0);
  return (
    <button onClick={onClick} data-testid={`waiter-table-card-${t.label.toLowerCase()}`}
      className={`text-left rounded-xl border p-3 transition-colors min-h-[112px] flex flex-col ${selected ? "ring-2 ring-amber-600" : ""} ${t.occupancy === "occupied" ? "bg-white border-amber-900/15" : "bg-stone-50 border-dashed border-stone-300"}`}>
      <div className="flex items-center justify-between">
        <span className="font-display text-xl font-bold">{t.label}</span>
        {reqs.length > 0 && <span className="flex items-center gap-1 text-xs font-bold text-white bg-orange-700 rounded-full px-2 py-0.5"><BellRing className="h-3 w-3" />{reqs.length}</span>}
      </div>
      <span className="text-xs text-stone-500">{t.waiter_name || "Unassigned"}</span>
      <div className="mt-auto pt-2 flex flex-wrap items-center gap-1">
        {t.occupancy === "free" ? <span className="text-xs text-stone-400">Free</span> : <>
          <span className="num text-sm font-semibold">{inr0(total)}</span>
          <span className="text-xs text-stone-500">· {t.sessions[0].order_count} order{t.sessions[0].order_count === 1 ? "" : "s"}</span>
        </>}
        {ready && <span className="text-[10px] font-bold bg-emerald-600 text-white rounded px-1.5">READY</span>}
        {delayed && <span className="text-[10px] font-bold bg-orange-100 text-orange-800 rounded px-1.5">LATE</span>}
        {flagged && <span className="text-[10px] font-bold bg-rose-100 text-rose-800 rounded px-1.5">86'd</span>}
      </div>
    </button>
  );
}

function WalkInDialog({ table, onClose, onCreated }) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      const { data } = await staffApi.post("/staff/sessions", { table_id: table.id, customer_name: name || null, customer_phone: phone || null });
      toast.success(`Table ${table.label} opened`);
      onCreated(data);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-sm" data-testid="walkin-dialog">
        <DialogHeader><DialogTitle>Open table {table.label}</DialogTitle></DialogHeader>
        <p className="text-sm text-stone-500">One shared bill for everyone at this table until the bill is generated.</p>
        <Input placeholder="Guest name (optional)" value={name} onChange={(e) => setName(e.target.value)} data-testid="walkin-name-input" />
        <Input placeholder="Mobile (optional, 10 digits)" inputMode="numeric" maxLength={10} value={phone} onChange={(e) => setPhone(e.target.value.replace(/\D/g, ""))} data-testid="walkin-phone-input" />
        <DialogFooter><Button disabled={busy} onClick={submit} className="bg-amber-600 hover:bg-amber-700" data-testid="walkin-create-button">{busy && <Spinner />} Open table</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function RequestsFeed({ list, onPick }) {
  if (!list?.length) return null;
  return (
    <div className="bg-white border border-orange-200 rounded-xl p-3" data-testid="waiter-requests-feed">
      <p className="text-xs font-bold uppercase tracking-widest text-orange-700 mb-2">Guest requests</p>
      <div className="flex flex-wrap gap-2">
        {list.map((r) => (
          <button key={r.id} onClick={() => onPick(r)} className="text-sm bg-orange-50 hover:bg-orange-100 border border-orange-200 rounded-full px-3 py-1" data-testid={`waiter-request-${r.type}-${r.table_label.toLowerCase()}`}>
            <b>{r.table_label}</b> · {REQUEST_LABEL[r.type]} · {r.session_label} <span className="text-stone-500">{minsSince(r.created_at)}m</span>{r.status === "ACKNOWLEDGED" ? " ✓" : ""}
          </button>
        ))}
      </div>
    </div>
  );
}

export default function WaiterApp() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const tableId = params.get("table");
  const sessionId = params.get("session");
  const tables = usePoll(() => staffApi.get("/staff/tables").then((r) => r.data), 5000);
  const reqs = usePoll(() => (can("requests.handle") ? staffApi.get("/staff/requests").then((r) => r.data) : []), 5000);
  const perf = usePoll(() => staffApi.get("/staff/me/performance").then((r) => r.data), 30000);
  const [walkIn, setWalkIn] = useState(false);
  const [fresh, setFresh] = useState(null);
  const pick = (t, s) => setParams(s ? { table: t, session: s } : { table: t });
  const table = tables.data?.find((t) => t.id === tableId);
  const refresh = () => { tables.reload(); reqs.reload(); perf.reload(); };
  const p = perf.data;
  return (
    <StaffShell right={p && <span className="hidden lg:inline text-xs text-stone-600" data-testid="waiter-perf-summary">Today: <b className="num">{inr0(p.revenue)}</b> · {p.bills} bills · {p.open_sessions} open</span>}>
      <div className="grid lg:grid-cols-[1fr_460px] gap-0">
        <div className={`p-4 sm:p-6 space-y-4 ${tableId ? "hidden lg:block" : ""}`}>
          <div className="flex items-end justify-between">
            <div><p className="text-xs font-bold uppercase tracking-widest text-amber-700">Floor</p><h1 className="text-2xl sm:text-3xl font-bold tracking-tight">Your tables</h1></div>
            <p className="text-sm text-stone-500 num">{tables.data?.filter((t) => t.occupancy === "occupied").length || 0}/{tables.data?.length || 0} occupied</p>
          </div>
          <RequestsFeed list={reqs.data} onPick={(r) => pick(r.table_id, r.session_id)} />
          {!tables.data ? <Spinner /> : tables.data.length === 0 ? <Empty title="No tables assigned to you" hint="Ask your manager to assign tables." testid="waiter-no-tables" /> : (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5 gap-3" data-testid="waiter-table-grid">
              {tables.data.map((t) => <TableCard key={t.id} t={t} selected={t.id === tableId} onClick={() => { pick(t.id, t.sessions[0]?.id); if (!t.sessions.length && can("orders.create")) setWalkIn(true); }} />)}
            </div>
          )}
        </div>
        <aside className={`border-l border-amber-900/10 bg-amber-50/40 p-4 sm:p-5 min-h-[calc(100vh-56px)] ${tableId ? "" : "hidden lg:block"}`}>
          {!table ? <Empty title="Select a table" hint="Tap a table to see guest sessions, orders and bills." testid="waiter-select-table" /> : (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <button className="lg:hidden p-1.5 rounded-full hover:bg-amber-100" onClick={() => setParams({})} data-testid="waiter-back-button"><ArrowLeft className="h-5 w-5" /></button>
                <h2 className="font-display text-xl font-bold">Table {table.label}</h2>
                <span className="text-xs text-stone-500">{table.waiter_name || "Unassigned"}</span>
                {can("orders.create") && !table.sessions.length && <Button size="sm" variant="outline" className="ml-auto" onClick={() => setWalkIn(true)} data-testid="waiter-new-session-button"><UserPlus className="h-4 w-4 mr-1" /> Open table</Button>}
              </div>
              {!table.sessions.length && !sessionId && <Empty title="Table is free" hint="Tap Open table to start one shared bill and take the order." testid="waiter-table-empty" />}
              {table.sessions[0] && sessionId !== table.sessions[0].id && (
                <Button size="sm" onClick={() => pick(table.id, table.sessions[0].id)} data-testid="waiter-open-current-session">Go to current bill</Button>
              )}
              {sessionId && <SessionPanel key={sessionId} sessionId={sessionId} autoEntry={fresh === sessionId} onChanged={refresh} />}
            </div>
          )}
        </aside>
      </div>
      {walkIn && table && <WalkInDialog table={table} onClose={() => setWalkIn(false)} onCreated={(s) => { setWalkIn(false); setFresh(s.id); tables.reload(); pick(table.id, s.id); }} />}
    </StaffShell>
  );
}
