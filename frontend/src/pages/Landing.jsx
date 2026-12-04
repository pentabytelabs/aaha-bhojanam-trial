import { Link } from "react-router-dom";
import { QrCode, ChefHat, ReceiptIndianRupee, Users, ArrowRight, UtensilsCrossed } from "lucide-react";
import { useAuth, homeFor } from "../context/AuthContext";

const HERO = "https://images.unsplash.com/photo-1789993494855-1f89bb27fecb?crop=entropy&cs=srgb&fm=jpg&q=80&w=1400";

const FEATURES = [
  { icon: QrCode, title: "QR self-ordering", text: "Guests scan, verify by OTP and order from their own phone. No app install." },
  { icon: Users, title: "Waiter workspace", text: "Multiple tables, separate guest sessions, running bills and requests in one view." },
  { icon: ChefHat, title: "Kitchen display", text: "Live queue by station, item-level progress, delays and instant 86-ing of items." },
  { icon: ReceiptIndianRupee, title: "Billing & UPI", text: "Configurable GST, verified payments, cash and card logging, PDF receipts." },
];

export default function Landing() {
  const { user } = useAuth();
  return (
    <div className="min-h-screen bg-[#fdfaf3]">
      <header className="max-w-6xl mx-auto px-5 sm:px-8 py-5 flex items-center justify-between">
        <div className="flex items-center gap-2" data-testid="brand-logo">
          <div className="h-9 w-9 rounded-lg leaf-bg flex items-center justify-center text-amber-300"><UtensilsCrossed className="h-5 w-5" /></div>
          <span className="font-display font-bold text-lg tracking-tight">AahaBhojanam</span>
        </div>
        <Link to={user ? homeFor(user) : "/login"} data-testid="landing-staff-login-link"
          className="text-sm font-semibold px-4 py-2 rounded-full bg-stone-900 text-white hover:bg-stone-800 transition-colors">
          {user ? "Open workspace" : "Staff login"}
        </Link>
      </header>
      <main className="max-w-6xl mx-auto px-5 sm:px-8 pt-6 sm:pt-12 pb-20 grid lg:grid-cols-[1.1fr_1fr] gap-10 items-center">
        <section>
          <p className="text-xs font-bold uppercase tracking-widest text-amber-700 mb-4">Paperless restaurant OS · Mysuru & Bengaluru</p>
          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight leading-[1.05] text-stone-900">
            From banana leaf<br />to bill, <span className="text-emerald-800">without paper.</span>
          </h1>
          <p className="mt-6 text-base sm:text-lg text-stone-600 max-w-xl leading-relaxed">
            AahaBhojanam runs ordering, kitchen, billing and payments on the phones, tablets and laptops your restaurant already owns. No POS terminal. No printers.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/login" data-testid="landing-get-started-button"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-amber-600 hover:bg-amber-700 text-white font-semibold transition-colors">
              Sign in to your restaurant <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="mt-12 grid sm:grid-cols-2 gap-x-8 gap-y-6">
            {FEATURES.map((f) => (
              <div key={f.title} className="flex gap-3">
                <f.icon className="h-5 w-5 text-amber-700 mt-0.5 shrink-0" />
                <div>
                  <p className="font-display font-semibold">{f.title}</p>
                  <p className="text-sm text-stone-600">{f.text}</p>
                </div>
              </div>
            ))}
          </div>
        </section>
        <section className="relative">
          <img src={HERO} alt="South Indian meals" className="w-full h-[420px] lg:h-[540px] object-cover rounded-[28px] shadow-xl" />
          <div className="absolute -bottom-6 left-6 right-6 sm:left-auto sm:right-8 sm:w-72 bg-white rounded-2xl shadow-lg border border-amber-900/10 p-4">
            <p className="text-xs uppercase tracking-widest font-bold text-emerald-800">Table T4 · Running bill</p>
            <p className="font-display text-2xl font-bold mt-1">3 orders · live</p>
            <p className="text-sm text-stone-500">Kitchen → Ready → Served → UPI verified</p>
          </div>
        </section>
      </main>
    </div>
  );
}
