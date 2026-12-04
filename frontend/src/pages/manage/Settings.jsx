import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Printer, Trash2 } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Switch } from "../../components/ui/switch";
import { BillBreakdown, Spinner } from "../../components/shared";
import { staffApi, errMsg } from "../../lib/api";
import { useAuth } from "../../context/AuthContext";
import { PageHead } from "./ManageLayout";

const FIELDS = [["name", "Restaurant name"], ["tagline", "Tagline"], ["address", "Address"], ["phone", "Phone"], ["email", "Email"], ["gstin", "GSTIN"], ["fssai", "FSSAI licence"], ["upi_vpa", "Restaurant UPI ID (shown as QR on bills)"], ["bill_prefix", "Bill number prefix"], ["opening_hours", "Opening hours"], ["receipt_footer", "Receipt footer"], ["timezone", "Timezone"]];

function preview(billing) {
  const sub = 100000;
  const sc = Math.round(sub * (billing.service_charge_pct || 0) / 100);
  const taxes = billing.taxes.map((t) => ({ ...t, amount: Math.round((sub + sc) * t.rate / 100) }));
  const gross = sub + sc + taxes.reduce((s, t) => s + t.amount, 0);
  const total = billing.rounding === "nearest_rupee" ? Math.round(gross / 100) * 100 : gross;
  return { subtotal: sub, discount_amount: 0, service_charge: sc, service_charge_pct: billing.service_charge_pct, taxes, round_off: total - gross, total };
}

export default function Settings() {
  const { can } = useAuth();
  const editable = can("settings.manage");
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const [printers, setPrinters] = useState([]);
  const [printerBusy, setPrinterBusy] = useState(false);
  useEffect(() => {
    staffApi.get("/manage/settings").then((r) => setF({ ...r.data, stations: r.data.stations.join(", ") })).catch((e) => toast.error(errMsg(e)));
    if (editable) staffApi.get("/manage/printers").then((r) => setPrinters(r.data.printers || [])).catch((e) => toast.error(errMsg(e)));
  }, [editable]);
  if (!f) return <Spinner />;
  const b = f.billing;
  const setB = (patch) => setF({ ...f, billing: { ...b, ...patch } });
  const save = async () => {
    setBusy(true);
    try {
      const body = { ...Object.fromEntries(FIELDS.map(([k]) => [k, f[k] || ""])), kitchen_capacity: parseInt(f.kitchen_capacity, 10), ordering_enabled: f.ordering_enabled,
        kitchen_mode: f.kitchen_mode || "screen", kitchen_printer: f.kitchen_printer || "",
        kitchen_printer_width: f.kitchen_printer_width || "80",
        main_bill_printer: f.main_bill_printer || "", bill_printer_width: f.bill_printer_width || "80",
        stations: f.stations.split(","), billing: { ...b, service_charge_pct: parseFloat(b.service_charge_pct || 0), taxes: b.taxes.map((t) => ({ name: t.name, rate: parseFloat(t.rate || 0) })) } };
      const { data } = await staffApi.put("/manage/settings", body);
      setF({ ...f, ...data, stations: data.stations.join(", ") });
      toast.success("Settings saved");
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  const testPrinter = async () => {
    setPrinterBusy(true);
    try {
      await staffApi.post("/manage/printer-test", { printer: f.kitchen_printer, width: f.kitchen_printer_width || "80" });
      toast.success("Test ticket sent to printer");
    } catch (e) { toast.error(errMsg(e)); }
    finally { setPrinterBusy(false); }
  };
  const testBillPrinter = async () => {
    setPrinterBusy(true);
    try {
      await staffApi.post("/manage/bill-printer-test", { printer: f.main_bill_printer, width_mm: parseInt(f.bill_printer_width || "80", 10) });
      toast.success("Bill printer test sent");
    } catch (e) { toast.error(errMsg(e)); }
    finally { setPrinterBusy(false); }
  };
  return (
    <div>
      <PageHead eyebrow="Configuration" title="Restaurant settings">
        {editable ? <Button disabled={busy} onClick={save} className="bg-amber-600 hover:bg-amber-700" data-testid="settings-save-button">{busy && <Spinner />} Save settings</Button> : <span className="text-sm text-stone-500">View only — administrator access required to edit</span>}
      </PageHead>
      <fieldset disabled={!editable} className="grid lg:grid-cols-[1fr_380px] gap-6">
        <div className="bg-white border border-amber-900/10 rounded-2xl p-5 grid sm:grid-cols-2 gap-4">
          {FIELDS.map(([k, l]) => (
            <div key={k} className="space-y-1"><Label>{l}</Label><Input value={f[k] || ""} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`settings-${k}`} /></div>
          ))}
          <div className="space-y-1"><Label>Kitchen parallel capacity (for ETA)</Label><Input type="number" value={f.kitchen_capacity} onChange={(e) => setF({ ...f, kitchen_capacity: e.target.value })} data-testid="settings-kitchen-capacity" /></div>
          <div className="space-y-1"><Label>Preparation stations (comma separated)</Label><Input value={f.stations} onChange={(e) => setF({ ...f, stations: e.target.value })} data-testid="settings-stations" /></div>
          <div className="sm:col-span-2 border rounded-xl p-4 space-y-3" data-testid="settings-kitchen-output">
            <div><Label>Kitchen order handling</Label><p className="text-xs text-stone-500 mt-1">Choose how each new waiter order reaches the kitchen.</p></div>
            <select className="h-10 w-full border rounded-md px-3 bg-white" value={f.kitchen_mode || "screen"} onChange={(e) => setF({ ...f, kitchen_mode: e.target.value })} data-testid="settings-kitchen-mode">
              <option value="screen">Kitchen to-do list on a phone or computer</option>
              <option value="printer">Print kitchen tickets automatically</option>
            </select>
            {(f.kitchen_mode || "screen") === "printer" && <div className="space-y-2 rounded-lg bg-amber-50 p-3">
              <Label>Kitchen thermal printer connected to this manager computer</Label>
              <div className="flex flex-wrap gap-2">
                <select className="h-10 min-w-0 flex-1 border rounded-md px-3 bg-white" value={f.kitchen_printer || ""} onChange={(e) => setF({ ...f, kitchen_printer: e.target.value })} data-testid="settings-kitchen-printer">
                  <option value="">Choose installed thermal printer</option>
                  {printers.map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
                <select className="h-10 border rounded-md px-3 bg-white" value={f.kitchen_printer_width || "80"} onChange={(e) => setF({ ...f, kitchen_printer_width: e.target.value })} data-testid="settings-kitchen-printer-width">
                  <option value="80">80 mm roll</option><option value="58">58 mm roll</option>
                </select>
                <Button type="button" variant="outline" disabled={!editable || !f.kitchen_printer || printerBusy} onClick={testPrinter} data-testid="settings-printer-test-button"><Printer className="h-4 w-4 mr-1" /> Test print</Button>
              </div>
              {!printers.length && <p className="text-xs text-orange-800">No printer found. Install the kitchen thermal printer in Windows on the computer running Aaha Bhojanam, then reload settings.</p>}
              <p className="text-xs text-stone-600">Kitchen tickets print from the computer running the local app. A cloud-hosted deployment will need the hotel's print bridge installed separately.</p>
            </div>}
          </div>
          <div className="sm:col-span-2 border rounded-xl p-4 space-y-3" data-testid="settings-main-bill-printer">
            <div><Label>Main bill thermal printer</Label><p className="text-xs text-stone-500 mt-1">Waiters can send bills here from any staff device. Install the thermal printer on the computer running the local app.</p></div>
            <div className="flex flex-wrap gap-2">
              <select className="h-10 min-w-0 flex-1 border rounded-md px-3 bg-white" value={f.main_bill_printer || ""} onChange={(e) => setF({ ...f, main_bill_printer: e.target.value })} data-testid="settings-main-bill-printer-select">
                <option value="">Choose installed thermal printer</option>
                {printers.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
              <select className="h-10 border rounded-md px-3 bg-white" value={f.bill_printer_width || "80"} onChange={(e) => setF({ ...f, bill_printer_width: e.target.value })} data-testid="settings-bill-printer-width">
                <option value="80">80 mm paper</option><option value="58">58 mm paper</option>
              </select>
              <Button type="button" variant="outline" disabled={!editable || !f.main_bill_printer || printerBusy} onClick={testBillPrinter} data-testid="settings-bill-printer-test-button"><Printer className="h-4 w-4 mr-1" /> Test print</Button>
            </div>
            {!printers.length && <p className="text-xs text-orange-800">No printers found. Install the bill thermal printer in Windows, then reload settings.</p>}
          </div>
          <label className="flex items-center gap-2 text-sm"><Switch checked={f.ordering_enabled} onCheckedChange={(v) => setF({ ...f, ordering_enabled: v })} data-testid="settings-ordering-enabled" /> Customer self-ordering via QR <span className="text-xs text-stone-500">(needs an SMS OTP provider)</span></label>
        </div>
        <div className="space-y-4">
          <div className="bg-white border border-amber-900/10 rounded-2xl p-5 space-y-3" data-testid="settings-billing">
            <p className="font-display font-semibold">Taxes & billing</p>
            {b.taxes.map((t, i) => (
              <div key={i} className="flex gap-2">
                <Input value={t.name} onChange={(e) => setB({ taxes: b.taxes.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)) })} data-testid={`settings-tax-name-${i}`} />
                <Input type="number" className="w-24" value={t.rate} onChange={(e) => setB({ taxes: b.taxes.map((x, j) => (j === i ? { ...x, rate: e.target.value } : x)) })} data-testid={`settings-tax-rate-${i}`} />
                <button type="button" onClick={() => setB({ taxes: b.taxes.filter((_, j) => j !== i) })}><Trash2 className="h-4 w-4 text-stone-400" /></button>
              </div>
            ))}
            <button type="button" className="text-sm text-amber-700 font-semibold" onClick={() => setB({ taxes: [...b.taxes, { name: "", rate: 0 }] })} data-testid="settings-add-tax">+ Add tax</button>
            <div className="space-y-1"><Label>Service charge %</Label><Input type="number" value={b.service_charge_pct} onChange={(e) => setB({ service_charge_pct: e.target.value })} data-testid="settings-service-charge" /></div>
            <div className="space-y-1"><Label>Rounding</Label>
              <select className="h-10 w-full border rounded-md px-2 bg-white" value={b.rounding} onChange={(e) => setB({ rounding: e.target.value })} data-testid="settings-rounding">
                <option value="nearest_rupee">Round total to nearest rupee (half-up)</option><option value="none">No rounding (paise)</option>
              </select></div>
            <p className="text-xs text-stone-500">Order: discount → service charge → each tax on (discounted amount + service charge), each rounded half-up to the paisa → optional round-off. Existing bills keep the configuration they were created with.</p>
            <div className="bg-amber-50 rounded-lg p-3"><p className="text-xs font-bold uppercase tracking-widest text-amber-700 mb-1">Preview on ₹1,000</p><BillBreakdown totals={preview({ ...b, service_charge_pct: parseFloat(b.service_charge_pct || 0), taxes: b.taxes.map((t) => ({ ...t, rate: parseFloat(t.rate || 0) })) })} testid="settings-preview" /></div>
          </div>
          <div className="bg-white border border-amber-900/10 rounded-2xl p-5 space-y-2" data-testid="settings-integrations">
            <p className="font-display font-semibold">Integrations</p>
            {Object.entries(f.integrations || {}).map(([k, v]) => (
              <div key={k} className="flex justify-between text-sm gap-3"><span className="text-xs font-bold text-stone-500">{k}</span><span className="text-right text-stone-700">{v}</span></div>
            ))}
          </div>
        </div>
      </fieldset>
    </div>
  );
}
