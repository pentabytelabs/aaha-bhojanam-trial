import { NavLink, Outlet } from "react-router-dom";
import { LayoutDashboard, Users2, ReceiptIndianRupee, UtensilsCrossed, QrCode, UserCog, Settings2, ScrollText, LayoutGrid, ChefHat, LogOut } from "lucide-react";
import { useAuth } from "../../context/AuthContext";

const LINKS = [
  ["/manage", "Dashboard", LayoutDashboard, ["reports.view"], true],
  ["/waiter", "Live floor", LayoutGrid, ["tables.view_all", "tables.view_assigned"]],
  ["/kitchen", "Kitchen", ChefHat, ["kitchen.view"]],
  ["/manage/sessions", "Sessions", Users2, ["tables.view_all"]],
  ["/manage/bills", "Bills & payments", ReceiptIndianRupee, ["reports.view"]],
  ["/manage/menu", "Menu", UtensilsCrossed, ["menu.manage"]],
  ["/manage/tables", "Tables & QR", QrCode, ["tables.manage"]],
  ["/manage/staff", "Staff & roles", UserCog, ["staff.manage"]],
  ["/manage/settings", "Settings", Settings2, ["settings.manage", "reports.view"]],
  ["/manage/audit", "Audit log", ScrollText, ["audit.view"]],
];

export const PageHead = ({ eyebrow, title, children }) => (
  <div className="flex flex-wrap items-end justify-between gap-3 mb-6">
    <div>
      <p className="text-xs font-bold uppercase tracking-widest text-amber-700">{eyebrow}</p>
      <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">{title}</h1>
    </div>
    <div className="flex flex-wrap gap-2 items-center">{children}</div>
  </div>
);

export default function ManageLayout() {
  const { can, user, restaurant, logout } = useAuth();
  const links = LINKS.filter((l) => can(...l[3]));
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[240px_1fr] bg-[#fdfaf3]">
      <aside className="bg-stone-900 text-stone-100 lg:min-h-screen lg:sticky lg:top-0 lg:h-screen flex lg:flex-col">
        <div className="hidden lg:block px-5 py-5 border-b border-stone-800">
          <p className="font-display font-bold text-amber-300">AahaBhojanam</p>
          <p className="text-xs text-stone-400 mt-0.5" data-testid="manage-restaurant-name">{restaurant?.name}</p>
        </div>
        <nav className="flex lg:flex-col gap-1 p-2 lg:p-3 scroll-x flex-1">
          {links.map(([to, label, Icon, , end]) => (
            <NavLink key={to} to={to} end={end} data-testid={`manage-nav-${label.toLowerCase().replace(/[^a-z]+/g, "-")}`}
              className={({ isActive }) => `flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${isActive ? "bg-amber-600 text-white" : "text-stone-300 hover:bg-stone-800"}`}>
              <Icon className="h-4 w-4" /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="hidden lg:flex items-center justify-between px-4 py-4 border-t border-stone-800">
          <div><p className="text-sm font-semibold" data-testid="staff-user-name">{user?.name}</p><p className="text-[11px] uppercase tracking-wider text-stone-400">{user?.role}</p></div>
          <button onClick={logout} className="p-2 rounded-full hover:bg-stone-800" data-testid="staff-logout-button"><LogOut className="h-4 w-4" /></button>
        </div>
      </aside>
      <main className="p-4 sm:p-8 min-w-0">
        <Outlet />
      </main>
    </div>
  );
}
