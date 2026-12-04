import { Link, NavLink } from "react-router-dom";
import { LogOut, UtensilsCrossed } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export default function StaffShell({ children, right }) {
  const { user, restaurant, logout, can } = useAuth();
  const links = [
    can("tables.view_assigned", "tables.view_all") && ["/waiter", "Tables"],
    can("kitchen.view") && ["/kitchen", "Kitchen"],
    can("reports.view", "menu.manage") && ["/manage", "Manage"],
  ].filter(Boolean);
  return (
    <div className="min-h-screen bg-[#fdfaf3]">
      <header className="sticky top-0 z-30 bg-white/90 backdrop-blur-md border-b border-amber-900/10">
        <div className="px-4 sm:px-6 h-14 flex items-center gap-4">
          <Link to="/" className="flex items-center gap-2 shrink-0">
            <span className="h-8 w-8 rounded-lg leaf-bg flex items-center justify-center text-amber-300" data-testid="staff-brand-logo"><UtensilsCrossed className="h-4 w-4" /></span>
            <span className="hidden sm:block font-display font-bold text-sm leading-tight">{restaurant?.name}</span>
          </Link>
          <nav className="flex gap-1 scroll-x">
            {links.map(([to, label]) => (
              <NavLink key={to} to={to} data-testid={`staff-nav-${label.toLowerCase()}`}
                className={({ isActive }) => `px-3 py-1.5 rounded-full text-sm whitespace-nowrap transition-colors ${isActive ? "bg-stone-900 text-white" : "text-stone-600 hover:bg-amber-100"}`}>
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            {right}
            <div className="text-right hidden md:block">
              <p className="text-sm font-semibold leading-tight" data-testid="staff-user-name">{user?.name}</p>
              <p className="text-[11px] uppercase tracking-wider text-stone-500">{user?.role}</p>
            </div>
            <button onClick={logout} className="p-2 rounded-full hover:bg-amber-100" title="Sign out" data-testid="staff-logout-button"><LogOut className="h-4 w-4" /></button>
          </div>
        </div>
      </header>
      {children}
    </div>
  );
}
