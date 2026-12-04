import { useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { toast } from "sonner";
import { Search, ShoppingBag, Trash2, UtensilsCrossed, ClipboardList, ReceiptIndianRupee, LogOut } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Switch } from "../../components/ui/switch";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "../../components/ui/sheet";
import { VegMark, Empty, Spinner } from "../../components/shared";
import { ItemConfigDialog, QtyStepper, cartLineFrom, mergeCart, cartPayload } from "../../components/ItemConfigDialog";
import { customerApi, errMsg, newKey } from "../../lib/api";
import { inr, slug } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";
import OtpDialog from "./OtpDialog";
import { OrdersView, BillView } from "./CustomerSession";

function MenuItemRow({ item, onAdd, canOrder }) {
  return (
    <div className={`flex gap-3 py-4 border-b border-amber-900/10 ${item.available ? "" : "opacity-55"}`} data-testid={`menu-item-${slug(item.name)}`}>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2"><VegMark veg={item.is_veg} /><p className="font-display font-semibold text-stone-900">{item.name}</p></div>
        <p className="num text-sm font-semibold mt-1">{inr(item.price)}{item.variants?.length ? <span className="text-stone-400 font-normal"> onwards</span> : null}</p>
        {item.description && <p className="text-sm text-stone-500 mt-1 line-clamp-2">{item.description}</p>}
        {item.allergens?.length > 0 && <p className="text-[11px] text-orange-700 mt-1">Contains: {item.allergens.join(", ")}</p>}
      </div>
      <div className="relative w-24 shrink-0 flex flex-col items-center">
        {item.image_url ? <img src={item.image_url} alt={item.name} className="w-24 h-20 object-cover rounded-xl" /> : <div className="w-24 h-6" />}
        {canOrder ? (
        <Button size="sm" disabled={!item.available} onClick={() => onAdd(item)} data-testid={`menu-item-add-button-${slug(item.name)}`}
          className={`${item.image_url ? "-mt-4" : ""} rounded-lg bg-white text-emerald-800 border border-emerald-700 hover:bg-emerald-50 shadow-sm font-bold px-5`}>
          {item.available ? "ADD" : "Sold out"}
        </Button>
        ) : !item.available && <span className="text-xs font-semibold text-stone-500 mt-1">Sold out</span>}
      </div>
    </div>
  );
}

function CartSheet({ open, onOpenChange, cart, setCart, items, onPlace, busy }) {
  const avail = Object.fromEntries(items.map((i) => [i.id, i.available]));
  const total = cart.reduce((s, c) => s + c.unit * c.qty, 0);
  const blocked = cart.some((c) => !avail[c.item_id]);
  const setQty = (key, q) => setCart((cs) => (q <= 0 ? cs.filter((c) => c.key !== key) : cs.map((c) => (c.key === key ? { ...c, qty: Math.min(50, q) } : c))));
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="bottom" className="max-h-[85vh] overflow-y-auto rounded-t-2xl" data-testid="cart-sheet">
        <SheetHeader><SheetTitle>Review your order</SheetTitle></SheetHeader>
        <div className="mt-3 space-y-3">
          {cart.map((c) => (
            <div key={c.key} className="flex items-start justify-between gap-3" data-testid={`cart-line-${slug(c.name)}`}>
              <div className="min-w-0">
                <div className="flex items-center gap-2"><VegMark veg={c.is_veg} size={12} /><span className="font-medium">{c.name}</span></div>
                {(c.variant_name || c.addon_names.length > 0) && <p className="text-xs text-stone-500">{[c.variant_name, ...c.addon_names].filter(Boolean).join(" · ")}</p>}
                {c.notes && <p className="text-xs italic text-amber-800">“{c.notes}”</p>}
                {!avail[c.item_id] && <p className="text-xs text-orange-700 font-semibold">Just went unavailable — please remove</p>}
              </div>
              <div className="flex flex-col items-end gap-1">
                <QtyStepper value={c.qty} onChange={(q) => setQty(c.key, q)} testid={`cart-qty-${slug(c.name)}`} />
                <span className="num text-sm">{inr(c.unit * c.qty)}</span>
              </div>
            </div>
          ))}
          <div className="flex justify-between font-semibold border-t pt-3"><span>Item total (before tax)</span><span className="num" data-testid="cart-total">{inr(total)}</span></div>
          <p className="text-xs text-stone-500">Prices and taxes are confirmed by the restaurant when you place the order.</p>
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => setCart([])} data-testid="cart-clear-button"><Trash2 className="h-4 w-4" /></Button>
            <Button className="flex-1 rounded-full bg-amber-600 hover:bg-amber-700 h-11" disabled={!cart.length || blocked || busy} onClick={onPlace} data-testid="cart-place-order-button">
              {busy && <Spinner />} Place order
            </Button>
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}

function MenuView({ pub, onAdd, canOrder }) {
  const [q, setQ] = useState("");
  const [veg, setVeg] = useState(false);
  const items = pub.items.filter((i) => (!veg || i.is_veg) && (!q || `${i.name} ${i.description}`.toLowerCase().includes(q.toLowerCase())));
  return (
    <div>
      <div className="flex items-center gap-2 sticky top-[60px] z-10 bg-[#fdfaf3] py-2">
        <div className="relative flex-1">
          <Search className="h-4 w-4 absolute left-3 top-3 text-stone-400" />
          <Input className="pl-9 rounded-full bg-white" placeholder="Search dosa, coffee…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="menu-search-input" />
        </div>
        <label className="flex items-center gap-1.5 text-xs font-semibold text-emerald-800"><Switch checked={veg} onCheckedChange={setVeg} data-testid="menu-veg-only-switch" />Veg</label>
      </div>
      <div className="scroll-x flex gap-2 py-2">
        {pub.categories.map((c) => (
          <a key={c.id} href={`#cat-${c.id}`} className="px-3 py-1.5 rounded-full bg-white border text-sm whitespace-nowrap hover:border-amber-500" data-testid={`customer-mobile-category-tab-${slug(c.name)}`}>{c.name}</a>
        ))}
      </div>
      {pub.categories.map((c) => {
        const list = items.filter((i) => i.category_id === c.id);
        if (!list.length) return null;
        return (
          <section key={c.id} id={`cat-${c.id}`} className="scroll-mt-32 pt-4">
            <h2 className="font-display text-lg font-bold">{c.name}</h2>
            {list.map((i) => <MenuItemRow key={i.id} item={i} onAdd={onAdd} canOrder={canOrder} />)}
          </section>
        );
      })}
      {!items.length && <div className="py-6"><Empty title="No dishes match" /></div>}
    </div>
  );
}

export default function CustomerApp() {
  const { qrToken } = useParams();
  const pubPoll = usePoll(() => customerApi().get(`/public/table/${qrToken}`).then((r) => r.data), 20000, qrToken);
  const pub = pubPoll.data;
  const tokenKey = pub ? (pub.restaurant.otp_required ? `aaha_cust_${pub.restaurant.id}` : `aaha_cust_${pub.restaurant.id}_${pub.table.id}`) : null;
  const [token, setToken] = useState(null);
  const [tab, setTab] = useState("menu");
  const [cart, setCart] = useState(() => JSON.parse(sessionStorage.getItem(`aaha_cart_${qrToken}`) || "[]"));
  const [config, setConfig] = useState(null);
  const [cartOpen, setCartOpen] = useState(false);
  const [otpOpen, setOtpOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const keyRef = useRef(null);
  useEffect(() => { if (tokenKey) setToken(localStorage.getItem(tokenKey)); }, [tokenKey]);
  useEffect(() => { sessionStorage.setItem(`aaha_cart_${qrToken}`, JSON.stringify(cart)); keyRef.current = null; }, [cart, qrToken]);
  const api = useMemo(() => customerApi(token), [token]);
  const logout = () => { localStorage.removeItem(tokenKey); setToken(null); };
  const sess = usePoll(async () => {
    if (!token) return null;
    try {
      return (await api.get("/customer/session")).data;
    } catch (e) {
      if (e.response?.status === 401) logout();
      throw e;
    }
  }, 5000, token || "none");

  const add = (item) => (item.variants?.length || item.addons?.length ? setConfig(item) : setCart((c) => mergeCart(c, cartLineFrom({ item, variantId: null, addonIds: [], qty: 1, notes: "" }))));
  const place = async (tok = token) => {
    if (!tok) { setOtpOpen(true); return; }
    setBusy(true);
    keyRef.current = keyRef.current || newKey();
    try {
      const { data } = await customerApi(tok).post("/customer/orders", { qr_token: qrToken, items: cartPayload(cart), idempotency_key: keyRef.current });
      toast.success(`Order #${data.order_no} sent to the kitchen`);
      setCart([]);
      setCartOpen(false);
      setTab("orders");
      sess.reload();
    } catch (e) {
      toast.error(errMsg(e));
      if (e.response?.status === 401 || e.response?.status === 403) { logout(); setOtpOpen(true); }
      pubPoll.reload();
    } finally {
      setBusy(false);
    }
  };

  if (pubPoll.error) return <div className="p-8 max-w-md mx-auto mt-20"><Empty title="Invalid table QR" hint={errMsg(pubPoll.error)} testid="customer-invalid-qr" /></div>;
  if (!pub) return <div className="p-10 flex justify-center"><Spinner /></div>;
  const orderingOn = pub.restaurant.ordering_enabled;
  const active = sess.data?.active;
  const otherTable = active && active.session.table_id !== pub.table.id;
  const cartCount = cart.reduce((s, c) => s + c.qty, 0);
  const TABS = [["menu", "Menu", UtensilsCrossed], ["orders", "My orders", ClipboardList], ["bill", "Bill", ReceiptIndianRupee]];
  return (
    <div className="max-w-md mx-auto min-h-screen pb-28" data-testid="customer-app">
      <header className="sticky top-0 z-20 bg-white/90 backdrop-blur-md border-b border-amber-900/10 px-4 h-[60px] flex items-center justify-between">
        <div className="min-w-0">
          <p className="font-display font-bold truncate" data-testid="customer-restaurant-name">{pub.restaurant.name}</p>
          <p className="text-xs text-stone-500">Table <b data-testid="customer-table-label">{pub.table.label}</b>{sess.data?.customer ? ` · ${sess.data.customer.name || "+91 ••" + sess.data.customer.phone.slice(-4)}` : ""}</p>
        </div>
        {token && <button onClick={logout} className="text-stone-400 hover:text-stone-700" title="Sign out" data-testid="customer-logout-button"><LogOut className="h-4 w-4" /></button>}
      </header>
      <div className="px-4">
        {!orderingOn && <p className="mt-3 text-sm bg-amber-100 text-amber-900 rounded-lg p-3" data-testid="customer-ordering-off-banner">Browse our menu here. To order, please call your waiter — they'll take it from your table.</p>}
        {otherTable && <p className="mt-3 text-sm bg-orange-100 text-orange-900 rounded-lg p-3" data-testid="customer-other-table-warning">You have an open session at {active.session.table_label}. New orders will be refused here.</p>}
        {(orderingOn || token) && <nav className="grid grid-cols-3 gap-1 bg-amber-100/60 rounded-full p-1 mt-3">
          {TABS.map(([k, label, Icon]) => (
            <button key={k} onClick={() => setTab(k)} data-testid={`customer-tab-${k}`}
              className={`flex items-center justify-center gap-1.5 text-sm py-2 rounded-full transition-colors ${tab === k ? "bg-white shadow-sm font-semibold" : "text-stone-600"}`}>
              <Icon className="h-4 w-4" />{label}{k === "orders" && active?.orders.length ? <span className="num text-xs">({active.orders.length})</span> : null}
            </button>
          ))}
        </nav>}
        <div className="mt-3">
          {tab === "menu" && <MenuView pub={pub} onAdd={add} canOrder={orderingOn} />}
          {tab === "orders" && (token ? <OrdersView data={sess.data} api={api} reload={sess.reload} /> : <Empty title="Verify your number to see orders" testid="orders-login-needed" />)}
          {tab === "bill" && (token ? <BillView data={sess.data} api={api} reload={sess.reload} sandbox={pub.sandbox.payments} /> : <Empty title="Verify your number to see your bill" testid="bill-login-needed" />)}
        </div>
      </div>
      {orderingOn && cartCount > 0 && tab === "menu" && (
        <div className="fixed bottom-4 left-0 right-0 px-4 z-30">
          <button onClick={() => setCartOpen(true)} data-testid="cart-floating-view-summary-button"
            className="max-w-md mx-auto w-full flex items-center justify-between bg-emerald-800 text-white rounded-2xl px-5 py-3.5 shadow-xl">
            <span className="flex items-center gap-2"><ShoppingBag className="h-5 w-5" /><span className="num">{cartCount}</span> item{cartCount > 1 ? "s" : ""}</span>
            <span className="font-semibold">View cart · <span className="num">{inr(cart.reduce((s, c) => s + c.unit * c.qty, 0))}</span></span>
          </button>
        </div>
      )}
      <ItemConfigDialog item={config} onClose={() => setConfig(null)} onAdd={(sel) => setCart((c) => mergeCart(c, cartLineFrom(sel)))} />
      <CartSheet open={cartOpen} onOpenChange={setCartOpen} cart={cart} setCart={setCart} items={pub.items} onPlace={() => place()} busy={busy} />
      <OtpDialog open={otpOpen} onOpenChange={setOtpOpen} qrToken={qrToken} otpRequired={pub.restaurant.otp_required}
        onVerified={(t) => { localStorage.setItem(tokenKey, t); setToken(t); setOtpOpen(false); toast.success(pub.restaurant.otp_required ? "Mobile verified" : "Welcome!"); if (cart.length) place(t); }} />
    </div>
  );
}
