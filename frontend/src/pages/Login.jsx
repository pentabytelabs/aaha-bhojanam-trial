import { useState } from "react";
import { useNavigate, Navigate } from "react-router-dom";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { Spinner } from "../components/shared";
import { useAuth, homeFor } from "../context/AuthContext";
import { errMsg } from "../lib/api";

export default function Login() {
  const { login, user } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to={homeFor(user)} replace />;
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const u = await login(email, password);
      nav(homeFor(u));
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex leaf-bg text-amber-100 p-12 flex-col justify-between">
        <span className="font-display font-bold text-xl">AahaBhojanam</span>
        <div>
          <p className="font-display text-4xl font-bold leading-tight text-white">One login per staff member.<br />Every action accountable.</p>
          <p className="mt-4 text-amber-100/80 max-w-md">Waiters, kitchen, managers and owners each get a workspace built for their job, with permissions you control.</p>
        </div>
        <span className="text-sm text-amber-100/60">Made for South Indian hospitality</span>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-5" data-testid="login-form">
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-amber-700">Staff sign in</p>
            <h1 className="text-3xl font-bold tracking-tight mt-1">Welcome back</h1>
          </div>
          <div className="space-y-2">
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} data-testid="login-email-input" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="password">Password</Label>
            <Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} data-testid="login-password-input" />
          </div>
          {error && <p className="text-sm text-orange-700" data-testid="login-error">{error}</p>}
          <Button type="submit" disabled={busy} className="w-full bg-amber-600 hover:bg-amber-700 rounded-full h-11" data-testid="login-submit-button">
            {busy && <Spinner />} Sign in
          </Button>
          <p className="text-xs text-stone-500">Customers don't need an account — they scan the QR code on their table.</p>
        </form>
      </div>
    </div>
  );
}
