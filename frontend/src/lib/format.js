export const inr = (p) =>
  ((p || 0) < 0 ? "-" : "") + "₹" + (Math.abs(p || 0) / 100).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const inr0 = (p) => "₹" + Math.round((p || 0) / 100).toLocaleString("en-IN");

export const fmtTime = (iso) =>
  iso ? new Date(iso).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) : "";

export const fmtDateTime = (iso) =>
  iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "";

export const minsSince = (iso) => Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));

export const slug = (s) => (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

export const todayISO = () => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

export const lineUnitEstimate = (item, variantId, addonIds) => {
  const v = (item.variants || []).find((x) => x.id === variantId);
  const add = (item.addons || []).filter((a) => addonIds.includes(a.id)).reduce((s, a) => s + a.price, 0);
  return item.price + (v ? v.price_delta : 0) + add;
};

export const REQUEST_LABEL = {
  bill: "Bill requested",
  waiter: "Needs waiter",
  card_payment: "Card payment help",
  cash_payment: "Cash payment",
  item_unavailable: "Item unavailable",
};
