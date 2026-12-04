import { useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Search } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { VegMark, Spinner } from "../../components/shared";
import { ItemConfigDialog, QtyStepper, cartLineFrom, mergeCart, cartPayload } from "../../components/ItemConfigDialog";
import { staffApi, errMsg, newKey } from "../../lib/api";
import { inr, slug } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";

export default function OrderEntry({ open, onOpenChange, session, onPlaced }) {
  const menu = usePoll(() => staffApi.get("/staff/menu").then((r) => r.data), open ? 15000 : 0, String(open));
  const [cart, setCart] = useState([]);
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("all");
  const [config, setConfig] = useState(null);
  const [busy, setBusy] = useState(false);
  const keyRef = useRef(null);
  const items = useMemo(() => (menu.data?.items || []).filter((i) => (cat === "all" || i.category_id === cat) && (!q || i.name.toLowerCase().includes(q.toLowerCase()))), [menu.data, q, cat]);
  const add = (item) => {
    keyRef.current = null;
    if (item.variants?.length || item.addons?.length) setConfig(item);
    else setCart((c) => mergeCart(c, cartLineFrom({ item, variantId: null, addonIds: [], qty: 1, notes: "" })));
  };
  const setQty = (key, qv) => { keyRef.current = null; setCart((cs) => (qv <= 0 ? cs.filter((c) => c.key !== key) : cs.map((c) => (c.key === key ? { ...c, qty: Math.min(50, qv) } : c)))); };
  const submit = async () => {
    setBusy(true);
    keyRef.current = keyRef.current || newKey();
    try {
      const { data } = await staffApi.post(`/staff/sessions/${session.id}/orders`, { items: cartPayload(cart), idempotency_key: keyRef.current });
      if (data.print_status === "FAILED") toast.error(`Order #${data.order_no} was sent, but the kitchen ticket did not print: ${data.print_detail || "Check the printer"}`);
      else toast.success(data.print_status === "QUEUED" ? `Order #${data.order_no} sent; kitchen ticket queued for printing` : `Order #${data.order_no} sent to kitchen`);
      setCart([]);
      keyRef.current = null;
      onPlaced();
      onOpenChange(false);
    } catch (e) {
      toast.error(errMsg(e));
      menu.reload();
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-4xl max-h-[90vh] overflow-hidden flex flex-col" data-testid="order-entry-dialog">
        <DialogHeader>
          <DialogTitle>
            Adding items for <span className="text-emerald-800" data-testid="order-entry-target">{session.label}</span> · Table {session.table_label}
          </DialogTitle>
        </DialogHeader>
        <div className="grid md:grid-cols-[1fr_300px] gap-4 min-h-0 flex-1 overflow-hidden">
          <div className="flex flex-col min-h-0">
            <div className="relative mb-2"><Search className="h-4 w-4 absolute left-3 top-3 text-stone-400" /><Input className="pl-9" placeholder="Search menu" value={q} onChange={(e) => setQ(e.target.value)} data-testid="order-entry-search" /></div>
            <div className="scroll-x flex gap-1.5 mb-2">
              {[{ id: "all", name: "All" }, ...(menu.data?.categories || [])].map((c) => (
                <button key={c.id} onClick={() => setCat(c.id)} className={`px-3 py-1 text-xs rounded-full border whitespace-nowrap ${cat === c.id ? "bg-stone-900 text-white" : "bg-white"}`} data-testid={`order-entry-cat-${slug(c.name)}`}>{c.name}</button>
              ))}
            </div>
            <div className="overflow-y-auto grid sm:grid-cols-2 gap-2 pr-1">
              {items.map((i) => (
                <button key={i.id} disabled={!i.available} onClick={() => add(i)} data-testid={`order-entry-item-${slug(i.name)}`}
                  className="text-left border rounded-lg p-2.5 bg-white hover:border-amber-500 disabled:opacity-40 disabled:cursor-not-allowed transition-colors">
                  <div className="flex items-center gap-1.5"><VegMark veg={i.is_veg} size={11} /><span className="font-medium text-sm">{i.name}</span></div>
                  <span className="num text-xs text-stone-600">{inr(i.price)}{!i.available && " · unavailable"}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="border rounded-xl p-3 bg-amber-50/50 flex flex-col min-h-0">
            <p className="text-xs font-bold uppercase tracking-widest text-amber-700 mb-2">Review before sending</p>
            <div className="flex-1 overflow-y-auto space-y-2">
              {!cart.length && <p className="text-sm text-stone-500">No items yet.</p>}
              {cart.map((c) => (
                <div key={c.key} className="flex justify-between gap-2 text-sm" data-testid={`order-entry-cart-${slug(c.name)}`}>
                  <div className="min-w-0"><p className="font-medium truncate">{c.name}</p><p className="text-xs text-stone-500">{[c.variant_name, ...c.addon_names].filter(Boolean).join(" · ")}</p></div>
                  <QtyStepper value={c.qty} onChange={(v) => setQty(c.key, v)} testid={`order-entry-qty-${slug(c.name)}`} />
                </div>
              ))}
            </div>
            <div className="border-t pt-2 mt-2 flex justify-between text-sm font-semibold"><span>Items total</span><span className="num">{inr(cart.reduce((s, c) => s + c.unit * c.qty, 0))}</span></div>
            <Button className="mt-2 bg-amber-600 hover:bg-amber-700" disabled={!cart.length || busy} onClick={submit} data-testid="order-entry-submit-button">
              {busy && <Spinner />} Send to kitchen
            </Button>
          </div>
        </div>
        <ItemConfigDialog item={config} onClose={() => setConfig(null)} onAdd={(sel) => setCart((c) => mergeCart(c, cartLineFrom(sel)))} />
      </DialogContent>
    </Dialog>
  );
}
