import { useState } from "react";
import { toast } from "sonner";
import { QrCode, ShieldCheck } from "lucide-react";
import { Switch } from "./ui/switch";
import { staffApi, errMsg } from "../lib/api";
import { usePoll } from "../hooks/usePoll";

export default function OrderingToggle() {
  const q = usePoll(() => staffApi.get("/manage/ordering").then((r) => r.data), 30000);
  const [busy, setBusy] = useState(false);
  if (!q.data) return null;
  const { enabled, otp_required: otp, sms_ready: smsReady } = q.data;
  const save = async (patch, msg) => {
    setBusy(true);
    try {
      const { data } = await staffApi.post("/manage/ordering", patch);
      q.setData(data);
      toast.success(msg);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  const blocked = otp && !smsReady;
  return (
    <div className={`flex flex-wrap items-center gap-4 rounded-xl border px-3 py-2 ${enabled ? "bg-emerald-50 border-emerald-300" : "bg-white border-amber-900/15"}`} data-testid="ordering-toggle">
      <div className="flex items-center gap-2">
        <QrCode className={`h-4 w-4 ${enabled ? "text-emerald-700" : "text-stone-400"}`} />
        <div className="leading-tight">
          <p className="text-sm font-semibold">Customer QR ordering</p>
          <p className="text-[11px] text-stone-500" data-testid="ordering-toggle-status">
            {enabled ? "On · guests order from their phones" : blocked ? "Off · turn OTP off or add SMS" : "Off · waiters take orders"}
          </p>
        </div>
        <Switch checked={enabled} disabled={busy || (!enabled && blocked)} data-testid="ordering-toggle-switch"
          onCheckedChange={(v) => save({ enabled: v }, v ? "Customers can now order from the table QR" : "Customer QR ordering turned off")} />
      </div>
      <div className="flex items-center gap-2 border-l pl-4">
        <ShieldCheck className={`h-4 w-4 ${otp ? "text-emerald-700" : "text-stone-400"}`} />
        <div className="leading-tight">
          <p className="text-sm font-semibold">Require OTP</p>
          <p className="text-[11px] text-stone-500" data-testid="otp-toggle-status">{otp ? (smsReady ? "Guests verify by SMS code" : "Needs an SMS provider") : "Mobile number only"}</p>
        </div>
        <Switch checked={otp} disabled={busy || (!otp && enabled && !smsReady)} data-testid="otp-toggle-switch"
          onCheckedChange={(v) => save({ otp_required: v }, v ? "Guests must verify with OTP" : "OTP off · guests enter just their mobile number")} />
      </div>
    </div>
  );
}
