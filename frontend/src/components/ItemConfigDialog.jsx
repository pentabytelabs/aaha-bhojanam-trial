import { useEffect, useState } from "react";
import { Minus, Plus } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "./ui/dialog";
import { Button } from "./ui/button";
import { Textarea } from "./ui/textarea";
import { VegMark } from "./shared";
import { inr, lineUnitEstimate, slug } from "../lib/format";

export function QtyStepper({ value, onChange, testid }) {
  return (
    <div className="inline-flex items-center border border-amber-600 rounded-full overflow-hidden" data-testid={testid}>
      <button type="button" className="px-2.5 py-1.5 text-amber-700 hover:bg-amber-50" onClick={() => onChange(value - 1)} data-testid={`${testid}-minus`}>
        <Minus className="h-3.5 w-3.5" />
      </button>
      <span className="num w-7 text-center text-sm font-semibold" data-testid={`${testid}-value`}>{value}</span>
      <button type="button" className="px-2.5 py-1.5 text-amber-700 hover:bg-amber-50" onClick={() => onChange(value + 1)} data-testid={`${testid}-plus`}>
        <Plus className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export function ItemConfigDialog({ item, onClose, onAdd }) {
  const [variantId, setVariantId] = useState(null);
  const [addonIds, setAddonIds] = useState([]);
  const [qty, setQty] = useState(1);
  const [notes, setNotes] = useState("");
  useEffect(() => {
    if (item) {
      setVariantId(item.variants?.[0]?.id || null);
      setAddonIds([]);
      setQty(1);
      setNotes("");
    }
  }, [item]);
  if (!item) return null;
  const unit = lineUnitEstimate(item, variantId, addonIds);
  const toggle = (id) => setAddonIds((a) => (a.includes(id) ? a.filter((x) => x !== id) : [...a, id]));
  return (
    <Dialog open={!!item} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-md" data-testid="item-config-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><VegMark veg={item.is_veg} /> {item.name}</DialogTitle>
          {item.description && <DialogDescription>{item.description}</DialogDescription>}
        </DialogHeader>
        {item.variants?.length > 0 && (
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-amber-700 mb-2">Choose one</p>
            <div className="grid grid-cols-2 gap-2">
              {item.variants.map((v) => (
                <button key={v.id} type="button" onClick={() => setVariantId(v.id)} data-testid={`variant-option-${slug(v.name)}`}
                  className={`border rounded-lg px-3 py-2 text-left text-sm transition-colors ${variantId === v.id ? "border-amber-600 bg-amber-50 font-semibold" : "border-stone-200 hover:border-amber-400"}`}>
                  {v.name}{v.price_delta ? <span className="num text-stone-500"> +{inr(v.price_delta)}</span> : null}
                </button>
              ))}
            </div>
          </div>
        )}
        {item.addons?.length > 0 && (
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-amber-700 mb-2">Add-ons</p>
            <div className="space-y-1.5">
              {item.addons.map((a) => (
                <label key={a.id} className="flex items-center justify-between border border-stone-200 rounded-lg px-3 py-2 text-sm cursor-pointer">
                  <span className="flex items-center gap-2">
                    <input type="checkbox" checked={addonIds.includes(a.id)} onChange={() => toggle(a.id)} data-testid={`addon-option-${slug(a.name)}`} className="accent-amber-600" />
                    {a.name}
                  </span>
                  <span className="num text-stone-500">+{inr(a.price)}</span>
                </label>
              ))}
            </div>
          </div>
        )}
        {item.allergens?.length > 0 && <p className="text-xs text-orange-700">Contains: {item.allergens.join(", ")}</p>}
        <Textarea placeholder="Notes for the kitchen (optional)" value={notes} maxLength={200} onChange={(e) => setNotes(e.target.value)} data-testid="item-config-notes" />
        <div className="flex items-center justify-between pt-1">
          <QtyStepper value={qty} onChange={(q) => setQty(Math.max(1, Math.min(50, q)))} testid="item-config-qty" />
          <Button className="bg-amber-600 hover:bg-amber-700 rounded-full px-6" data-testid="item-config-add-button"
            onClick={() => { onAdd({ item, variantId, addonIds, qty, notes }); onClose(); }}>
            Add · <span className="num">{inr(unit * qty)}</span>
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export const cartLineFrom = ({ item, variantId, addonIds, qty, notes }) => ({
  key: `${item.id}|${variantId || ""}|${[...addonIds].sort().join(",")}|${notes || ""}`,
  item_id: item.id, name: item.name, is_veg: item.is_veg, variant_id: variantId, addon_ids: addonIds, qty, notes,
  variant_name: (item.variants || []).find((v) => v.id === variantId)?.name,
  addon_names: (item.addons || []).filter((a) => addonIds.includes(a.id)).map((a) => a.name),
  unit: lineUnitEstimate(item, variantId, addonIds),
});

export const mergeCart = (cart, line) => {
  const ex = cart.find((c) => c.key === line.key);
  if (ex) return cart.map((c) => (c.key === line.key ? { ...c, qty: Math.min(50, c.qty + line.qty) } : c));
  return [...cart, line];
};

export const cartPayload = (cart) =>
  cart.map((c) => ({ item_id: c.item_id, variant_id: c.variant_id, addon_ids: c.addon_ids, qty: c.qty, notes: c.notes || null }));
