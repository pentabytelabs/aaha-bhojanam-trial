import { useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, History, Archive, ArchiveRestore, Pencil } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../../components/ui/dialog";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Switch } from "../../components/ui/switch";
import { Textarea } from "../../components/ui/textarea";
import { VegMark, Spinner } from "../../components/shared";
import { staffApi, errMsg } from "../../lib/api";
import { inr, fmtDateTime, slug } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";
import { PageHead } from "./ManageLayout";

const toForm = (it, cats) => it ? {
  ...it, price: it.price / 100, allergens: (it.allergens || []).join(", "), dietary: (it.dietary || []).join(", "),
  variants: it.variants.map((v) => ({ ...v, price_delta: v.price_delta / 100 })), addons: it.addons.map((a) => ({ ...a, price: a.price / 100 })),
} : { category_id: cats[0]?.id, name: "", description: "", price: "", image_url: "", is_veg: true, allergens: "", dietary: "", variants: [], addons: [], prep_minutes: 10, station: "kitchen", sort: 0 };

function RowsEditor({ label, rows, setRows, priceKey, testid }) {
  return (
    <div>
      <div className="flex items-center justify-between"><Label>{label}</Label>
        <button type="button" className="text-xs text-amber-700 font-semibold" onClick={() => setRows([...rows, { name: "", [priceKey]: 0 }])} data-testid={`${testid}-add`}>+ Add</button></div>
      {rows.map((r, i) => (
        <div key={i} className="flex gap-2 mt-1.5">
          <Input placeholder="Name" value={r.name} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} data-testid={`${testid}-name-${i}`} />
          <Input type="number" className="w-28" placeholder="₹" value={r[priceKey]} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, [priceKey]: e.target.value } : x)))} data-testid={`${testid}-price-${i}`} />
          <button type="button" onClick={() => setRows(rows.filter((_, j) => j !== i))} className="text-stone-400 hover:text-orange-700"><Trash2 className="h-4 w-4" /></button>
        </div>
      ))}
    </div>
  );
}

function ItemDialog({ item, cats, stations, onClose, onSaved }) {
  const [f, setF] = useState(toForm(item, cats));
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? e.target.value : e });
  const save = async () => {
    setBusy(true);
    const body = {
      category_id: f.category_id, name: f.name, description: f.description || "", price: parseFloat(f.price || 0), image_url: f.image_url || "",
      is_veg: f.is_veg, prep_minutes: f.prep_minutes === "" ? null : parseInt(f.prep_minutes, 10), station: f.station, sort: parseInt(f.sort || 0, 10),
      allergens: f.allergens.split(","), dietary: f.dietary.split(","),
      variants: f.variants.filter((v) => v.name).map((v) => ({ id: v.id, name: v.name, price_delta: parseFloat(v.price_delta || 0) })),
      addons: f.addons.filter((a) => a.name).map((a) => ({ id: a.id, name: a.name, price: parseFloat(a.price || 0) })),
    };
    try {
      if (item) await staffApi.put(`/manage/items/${item.id}`, body);
      else await staffApi.post("/manage/items", body);
      toast.success("Menu item saved");
      onSaved();
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="menu-item-dialog">
        <DialogHeader><DialogTitle>{item ? `Edit ${item.name}` : "New menu item"}</DialogTitle></DialogHeader>
        <div className="grid sm:grid-cols-2 gap-3">
          <div className="space-y-1"><Label>Name</Label><Input value={f.name} onChange={set("name")} data-testid="item-form-name" /></div>
          <div className="space-y-1"><Label>Category</Label>
            <select className="h-10 w-full border rounded-md px-2 bg-white" value={f.category_id} onChange={set("category_id")} data-testid="item-form-category">{cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
          <div className="space-y-1"><Label>Base price (₹)</Label><Input type="number" value={f.price} onChange={set("price")} data-testid="item-form-price" /></div>
          <div className="space-y-1"><Label>Prep time (min)</Label><Input type="number" value={f.prep_minutes ?? ""} onChange={set("prep_minutes")} data-testid="item-form-prep" /></div>
          <div className="space-y-1"><Label>Station</Label>
            <select className="h-10 w-full border rounded-md px-2 bg-white" value={f.station} onChange={set("station")} data-testid="item-form-station">{stations.map((s) => <option key={s}>{s}</option>)}</select></div>
          <div className="flex items-center gap-2 pt-6"><Switch checked={f.is_veg} onCheckedChange={set("is_veg")} data-testid="item-form-veg" /><Label>Vegetarian</Label></div>
          <div className="sm:col-span-2 space-y-1"><Label>Description</Label><Textarea value={f.description} onChange={set("description")} data-testid="item-form-description" /></div>
          <div className="sm:col-span-2 space-y-1"><Label>Image URL</Label><Input value={f.image_url} onChange={set("image_url")} data-testid="item-form-image" /></div>
          <div className="space-y-1"><Label>Allergens (comma separated)</Label><Input value={f.allergens} onChange={set("allergens")} data-testid="item-form-allergens" /></div>
          <div className="space-y-1"><Label>Dietary tags</Label><Input value={f.dietary} onChange={set("dietary")} placeholder="Jain, Gluten-free" data-testid="item-form-dietary" /></div>
          <RowsEditor label="Variants (pick one, price is extra over base)" rows={f.variants} setRows={(v) => setF({ ...f, variants: v })} priceKey="price_delta" testid="item-form-variant" />
          <RowsEditor label="Add-ons" rows={f.addons} setRows={(v) => setF({ ...f, addons: v })} priceKey="price" testid="item-form-addon" />
        </div>
        <DialogFooter><Button disabled={busy || !f.name || f.price === ""} onClick={save} className="bg-amber-600 hover:bg-amber-700" data-testid="item-form-save-button">{busy && <Spinner />} Save item</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function HistoryDialog({ item, onClose }) {
  const q = usePoll(() => staffApi.get(`/manage/items/${item.id}/availability-history`).then((r) => r.data), 0, item.id);
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent data-testid="availability-history-dialog">
        <DialogHeader><DialogTitle>Availability history · {item.name}</DialogTitle></DialogHeader>
        {!q.data ? <Spinner /> : q.data.length === 0 ? <p className="text-sm text-stone-500">No changes recorded.</p> : (
          <ul className="text-sm space-y-1.5">{q.data.map((a) => <li key={a.id}><b>{a.available ? "Available" : "Unavailable"}</b> · {a.by} · {fmtDateTime(a.at)}{a.reason ? ` · ${a.reason}` : ""}</li>)}</ul>
        )}
      </DialogContent>
    </Dialog>
  );
}

export default function MenuAdmin() {
  const q = usePoll(() => staffApi.get("/manage/menu").then((r) => r.data), 0);
  const [edit, setEdit] = useState(null);
  const [hist, setHist] = useState(null);
  const [newCat, setNewCat] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const call = async (fn, msg) => { try { await fn(); if (msg) toast.success(msg); q.reload(); } catch (e) { toast.error(errMsg(e)); } };
  if (!q.data) return <Spinner />;
  const { categories, items, stations } = q.data;
  return (
    <div>
      <PageHead eyebrow="Menu" title="Menu management">
        <label className="flex items-center gap-2 text-sm"><Switch checked={showArchived} onCheckedChange={setShowArchived} data-testid="menu-show-archived" /> Show archived</label>
        <Button className="bg-amber-600 hover:bg-amber-700" onClick={() => setEdit({ item: null })} disabled={!categories.length} data-testid="menu-new-item-button"><Plus className="h-4 w-4 mr-1" /> New item</Button>
      </PageHead>
      <div className="flex flex-wrap gap-2 mb-6">
        <Input className="w-56" placeholder="New category name" value={newCat} onChange={(e) => setNewCat(e.target.value)} data-testid="menu-new-category-input" />
        <Button variant="outline" disabled={!newCat.trim()} onClick={() => call(() => staffApi.post("/manage/categories", { name: newCat.trim(), sort: categories.length }), "Category added").then(() => setNewCat(""))} data-testid="menu-add-category-button">Add category</Button>
      </div>
      <div className="space-y-6">
        {categories.filter((c) => showArchived || !c.archived).map((c) => (
          <section key={c.id} className="bg-white border border-amber-900/10 rounded-2xl" data-testid={`menu-category-${slug(c.name)}`}>
            <div className="flex items-center justify-between px-4 py-3 border-b">
              <p className="font-display font-bold">{c.name} {c.archived && <span className="text-xs text-stone-400">(archived)</span>}</p>
              <button className="text-xs text-stone-500 hover:text-stone-900" onClick={() => call(() => staffApi.put(`/manage/categories/${c.id}`, { name: c.name, sort: c.sort, archived: !c.archived }), c.archived ? "Category restored" : "Category archived")} data-testid={`menu-category-archive-${slug(c.name)}`}>
                {c.archived ? "Restore" : "Archive"}
              </button>
            </div>
            <div className="divide-y">
              {items.filter((i) => i.category_id === c.id && (showArchived || !i.archived)).map((i) => (
                <div key={i.id} className={`flex flex-wrap items-center gap-3 px-4 py-2.5 ${i.archived ? "opacity-50" : ""}`} data-testid={`menu-admin-item-${slug(i.name)}`}>
                  <VegMark veg={i.is_veg} size={12} />
                  <div className="flex-1 min-w-[160px]"><p className="font-medium">{i.name}</p><p className="text-xs text-stone-500">{i.station} · {i.prep_minutes ?? "—"} min{i.variants.length ? ` · ${i.variants.length} variants` : ""}{i.addons.length ? ` · ${i.addons.length} add-ons` : ""}</p></div>
                  <span className="num w-24 text-right">{inr(i.price)}</span>
                  <label className="flex items-center gap-1.5 text-xs w-28"><Switch checked={i.available} disabled={i.archived} onCheckedChange={(v) => call(() => staffApi.post(`/manage/items/${i.id}/availability`, { available: v, reason: "Changed by manager" }))} data-testid={`menu-admin-available-${slug(i.name)}`} />{i.available ? "Available" : "Unavailable"}</label>
                  <button onClick={() => setEdit({ item: i })} className="p-1.5 hover:bg-amber-50 rounded" title="Edit" data-testid={`menu-admin-edit-${slug(i.name)}`}><Pencil className="h-4 w-4" /></button>
                  <button onClick={() => setHist(i)} className="p-1.5 hover:bg-amber-50 rounded" title="Availability history" data-testid={`menu-admin-history-${slug(i.name)}`}><History className="h-4 w-4" /></button>
                  <button onClick={() => call(() => staffApi.post(`/manage/items/${i.id}/archive`, { archived: !i.archived }), i.archived ? "Restored" : "Archived")} className="p-1.5 hover:bg-amber-50 rounded" title={i.archived ? "Restore" : "Archive"} data-testid={`menu-admin-archive-${slug(i.name)}`}>
                    {i.archived ? <ArchiveRestore className="h-4 w-4" /> : <Archive className="h-4 w-4" />}
                  </button>
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
      {edit && <ItemDialog item={edit.item} cats={categories.filter((c) => !c.archived)} stations={stations} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); q.reload(); }} />}
      {hist && <HistoryDialog item={hist} onClose={() => setHist(null)} />}
    </div>
  );
}
