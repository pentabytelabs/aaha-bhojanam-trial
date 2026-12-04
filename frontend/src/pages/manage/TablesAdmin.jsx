import { useState } from "react";
import { toast } from "sonner";
import { QRCodeSVG } from "qrcode.react";
import { ExternalLink, RefreshCw, Plus, Printer } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Switch } from "../../components/ui/switch";
import { Spinner } from "../../components/shared";
import { staffApi, errMsg } from "../../lib/api";
import { usePoll } from "../../hooks/usePoll";
import { PageHead } from "./ManageLayout";

function TableCard({ t, staff, reload }) {
  const [label, setLabel] = useState(t.label);
  const [seats, setSeats] = useState(t.seats);
  const url = `${window.location.origin}/t/${t.qr_token}`;
  const call = async (fn, msg) => { try { await fn(); toast.success(msg); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const id = t.label.toLowerCase();
  return (
    <div className={`bg-white border border-amber-900/10 rounded-2xl p-4 space-y-3 ${t.active ? "" : "opacity-60"}`} data-testid={`table-admin-card-${id}`}>
      <div className="flex gap-3">
        <div className="bg-white border rounded-lg p-1.5"><QRCodeSVG value={url} size={92} data-testid={`table-qr-${id}`} /></div>
        <div className="flex-1 space-y-1.5">
          <div className="flex gap-1.5">
            <Input value={label} onChange={(e) => setLabel(e.target.value)} className="h-8 font-display font-bold" data-testid={`table-label-input-${id}`} />
            <Input type="number" value={seats} onChange={(e) => setSeats(e.target.value)} className="h-8 w-16" title="Seats" data-testid={`table-seats-input-${id}`} />
          </div>
          <select className="h-8 w-full border rounded-md px-2 text-sm bg-white" value={t.assigned_waiter_id || ""} data-testid={`table-assign-select-${id}`}
            onChange={(e) => call(() => staffApi.post(`/manage/tables/${t.id}/assign`, { waiter_id: e.target.value || null }), "Waiter assigned")}>
            <option value="">Unassigned (any waiter)</option>
            {staff.filter((s) => s.active && ["waiter", "manager"].includes(s.role)).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <label className="flex items-center gap-2 text-xs"><Switch checked={t.active} onCheckedChange={(v) => call(() => staffApi.put(`/manage/tables/${t.id}`, { label, seats: parseInt(seats, 10), active: v, sort: t.sort }), v ? "Activated" : "Deactivated")} data-testid={`table-active-switch-${id}`} /> Active</label>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="outline" disabled={label === t.label && String(seats) === String(t.seats)} onClick={() => call(() => staffApi.put(`/manage/tables/${t.id}`, { label, seats: parseInt(seats, 10), active: t.active, sort: t.sort }), "Table saved")} data-testid={`table-save-button-${id}`}>Save</Button>
        <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm px-3 rounded-md border h-9" data-testid={`table-open-customer-link-${id}`}><ExternalLink className="h-3.5 w-3.5" /> Customer view</a>
        <Button size="sm" variant="ghost" onClick={() => window.confirm("Old printed QR codes for this table will stop working. Continue?") && call(() => staffApi.post(`/manage/tables/${t.id}/regenerate-qr`), "New QR generated")} data-testid={`table-regenerate-qr-${id}`}><RefreshCw className="h-3.5 w-3.5 mr-1" /> New QR</Button>
      </div>
    </div>
  );
}

export default function TablesAdmin() {
  const tables = usePoll(() => staffApi.get("/manage/tables").then((r) => r.data), 0);
  const staff = usePoll(() => staffApi.get("/manage/staff").then((r) => r.data), 0);
  const [label, setLabel] = useState("");
  const add = async () => {
    try {
      await staffApi.post("/manage/tables", { label, seats: 4, active: true, sort: (tables.data?.length || 0) + 1 });
      setLabel("");
      toast.success("Table added");
      tables.reload();
    } catch (e) {
      toast.error(errMsg(e));
    }
  };
  return (
    <div>
      <PageHead eyebrow="Floor" title="Tables & QR codes">
        <a href="/print/qr" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 h-10 px-4 rounded-md bg-stone-900 text-white text-sm font-medium hover:bg-stone-800" data-testid="table-print-qr-sheet-button"><Printer className="h-4 w-4" /> Print QR sheet</a>
        <Input placeholder="New table label e.g. T9" value={label} onChange={(e) => setLabel(e.target.value)} className="w-48" data-testid="table-new-label-input" />
        <Button onClick={add} disabled={!label.trim()} className="bg-amber-600 hover:bg-amber-700" data-testid="table-add-button"><Plus className="h-4 w-4 mr-1" /> Add table</Button>
      </PageHead>
      <p className="text-sm text-stone-500 mb-4">Each QR opens the menu for that table only. It does not give access to any guest's bill — guests verify their own mobile number.</p>
      {!tables.data || !staff.data ? <Spinner /> : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {tables.data.map((t) => <TableCard key={t.id + t.qr_token} t={t} staff={staff.data} reload={tables.reload} />)}
        </div>
      )}
    </div>
  );
}
