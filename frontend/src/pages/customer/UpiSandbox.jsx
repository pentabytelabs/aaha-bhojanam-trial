import { useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { toast } from "sonner";
import { FlaskConical, CheckCircle2, XCircle } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Spinner } from "../../components/shared";
import { errMsg } from "../../lib/api";
import { inr, fmtTime } from "../../lib/format";

export default function UpiSandbox({ api, bill, initial, onSettled, onClose }) {
  const [payment, setPayment] = useState(initial || null);
  const [busy, setBusy] = useState(false);

  const start = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/customer/payments/upi", { bill_id: bill.id });
      setPayment(data);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    if (!initial) start();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    if (!payment || payment.status !== "PENDING") return undefined;
    const id = setInterval(async () => {
      try {
        const { data } = await api.get(`/customer/payments/${payment.id}`);
        setPayment(data);
      } catch {
        /* keep polling */
      }
    }, 3000);
    return () => clearInterval(id);
  }, [payment, api]);
  useEffect(() => {
    if (payment && payment.status !== "PENDING") onSettled(payment);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [payment?.status]);

  const simulate = async (outcome) => {
    setBusy(true);
    try {
      const { data } = await api.post(`/sandbox/upi/${payment.id}/simulate`, { outcome });
      setPayment(data);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  const cancel = async () => {
    if (payment?.status === "PENDING") await api.post(`/customer/payments/${payment.id}/cancel`).catch(() => {});
    onClose();
  };

  if (!payment) return <div className="p-6 flex justify-center"><Spinner /></div>;
  if (payment.status === "SUCCESS")
    return (
      <div className="rounded-xl bg-emerald-50 border border-emerald-300 p-4 flex gap-3" data-testid="upi-success">
        <CheckCircle2 className="h-6 w-6 text-emerald-700" />
        <div><p className="font-semibold text-emerald-900">Payment verified</p><p className="text-sm text-emerald-800">Ref {payment.provider_ref}</p></div>
      </div>
    );
  if (payment.status !== "PENDING")
    return (
      <div className="rounded-xl bg-orange-50 border border-orange-300 p-4 space-y-3" data-testid="upi-failed">
        <div className="flex gap-3">
          <XCircle className="h-6 w-6 text-orange-700" />
          <div><p className="font-semibold text-orange-900">Payment {payment.status.toLowerCase()}</p><p className="text-sm text-orange-800">{payment.failure_reason}. Your order and bill are safe.</p></div>
        </div>
        <div className="flex gap-2">
          <Button size="sm" className="bg-amber-600 hover:bg-amber-700" onClick={() => { setPayment(null); start(); }} data-testid="upi-retry-button">Retry UPI</Button>
          <Button size="sm" variant="outline" onClick={onClose} data-testid="upi-close-button">Pay with waiter instead</Button>
        </div>
      </div>
    );
  return (
    <div className="rounded-xl border border-amber-900/15 bg-white p-4 space-y-4" data-testid="upi-pending">
      <div className="flex items-start gap-4">
        <div className="bg-white p-2 border rounded-lg"><QRCodeSVG value={payment.upi_uri} size={116} data-testid="upi-qr" /></div>
        <div className="text-sm space-y-1">
          <p className="font-display font-bold text-xl num">{inr(payment.amount)}</p>
          <p className="text-stone-500">Ref <span className="num">{payment.provider_ref}</span></p>
          <p className="text-stone-500">Expires {fmtTime(payment.expires_at)}</p>
          <a href={payment.upi_uri} className="inline-block text-amber-700 font-semibold underline" data-testid="upi-open-app-link">Open UPI app</a>
        </div>
      </div>
      <p className="text-xs text-stone-500 flex items-center gap-2"><Spinner /> Waiting for verified confirmation from the payment provider…</p>
      {payment.is_sandbox && (
        <div className="rounded-lg border-2 border-dashed border-sky-500 bg-sky-50 p-3" data-testid="upi-sandbox-panel">
          <p className="text-xs font-bold tracking-widest text-sky-800 flex items-center gap-1"><FlaskConical className="h-3.5 w-3.5" /> UPI SANDBOX SIMULATOR — NO REAL MONEY</p>
          <p className="text-xs text-sky-900 mt-1">Simulates the provider's signed webhook. Not a live payment gateway.</p>
          <div className="flex gap-2 mt-2">
            <Button size="sm" disabled={busy} className="bg-emerald-700 hover:bg-emerald-800" onClick={() => simulate("success")} data-testid="upi-sandbox-simulate-pay-button">Simulate success</Button>
            <Button size="sm" disabled={busy} variant="outline" className="border-orange-600 text-orange-700" onClick={() => simulate("failure")} data-testid="upi-sandbox-simulate-fail-button">Simulate failure</Button>
          </div>
        </div>
      )}
      <Button variant="ghost" size="sm" onClick={cancel} data-testid="upi-cancel-button">Cancel UPI payment</Button>
    </div>
  );
}
