import { useEffect, useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "../../components/ui/dialog";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Spinner } from "../../components/shared";
import { customerApi, errMsg } from "../../lib/api";

export default function OtpDialog({ open, onOpenChange, qrToken, onVerified, otpRequired = true }) {
  const [step, setStep] = useState("phone");
  const [phone, setPhone] = useState("");
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [devOtp, setDevOtp] = useState(null);
  const [cooldown, setCooldown] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  const request = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await customerApi().post("/public/otp/request", { qr_token: qrToken, phone });
      setDevOtp(data.dev_otp || null);
      setCooldown(data.resend_after);
      setStep("code");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  const startGuest = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await customerApi().post("/public/guest/start", { qr_token: qrToken, phone, name: name || null });
      onVerified(data.token);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  const verify = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await customerApi().post("/public/otp/verify", { qr_token: qrToken, phone, code, name: name || null });
      onVerified(data.token);
      setStep("phone");
      setCode("");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-sm" data-testid="otp-dialog">
        <DialogHeader>
          <DialogTitle>{otpRequired ? "Verify your mobile" : "Your mobile number"}</DialogTitle>
          <DialogDescription>{otpRequired ? "We use it to keep your orders and bill private to you." : "So your waiter knows whose order it is. Everyone at this table shares one bill."}</DialogDescription>
        </DialogHeader>
        {step === "phone" ? (
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <span className="px-3 h-10 flex items-center rounded-md border bg-stone-50 text-sm num">+91</span>
              <Input inputMode="numeric" maxLength={10} placeholder="10-digit mobile number" value={phone}
                onChange={(e) => setPhone(e.target.value.replace(/\D/g, ""))} data-testid="otp-phone-input" />
            </div>
            <Input placeholder="Your name (optional)" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} data-testid="otp-name-input" />
            <Button className="w-full bg-amber-600 hover:bg-amber-700 rounded-full" disabled={phone.length !== 10 || busy} onClick={otpRequired ? request : startGuest} data-testid="otp-send-button">
              {busy && <Spinner />} {otpRequired ? "Send OTP" : "Continue"}
            </Button>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-stone-600">Enter the 6-digit code sent to <span className="num font-semibold">+91 {phone}</span></p>
            {devOtp && (
              <div className="rounded-lg border border-dashed border-sky-500 bg-sky-50 px-3 py-2 text-sm" data-testid="otp-dev-banner">
                <span className="font-bold text-sky-800">DEV MODE · no SMS provider configured.</span> Your OTP is{" "}
                <span className="num font-bold" data-testid="otp-dev-code">{devOtp}</span>
              </div>
            )}
            <Input inputMode="numeric" maxLength={6} placeholder="••••••" className="num text-center text-xl tracking-[0.5em]" value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} data-testid="otp-code-input" />
            <Button className="w-full bg-amber-600 hover:bg-amber-700 rounded-full" disabled={code.length !== 6 || busy} onClick={verify} data-testid="otp-verify-button">
              {busy && <Spinner />} Verify & continue
            </Button>
            <div className="flex justify-between text-sm">
              <button className="text-stone-500 underline" onClick={() => setStep("phone")} data-testid="otp-change-number">Change number</button>
              <button className="text-amber-700 font-semibold disabled:text-stone-400" disabled={cooldown > 0 || busy} onClick={request} data-testid="otp-resend-button">
                {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend OTP"}
              </button>
            </div>
          </div>
        )}
        {error && <p className="text-sm text-orange-700" data-testid="otp-error">{error}</p>}
      </DialogContent>
    </Dialog>
  );
}
