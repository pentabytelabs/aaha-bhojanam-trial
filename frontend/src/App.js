import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "./components/ui/sonner";
import { AuthProvider, RequireStaff } from "./context/AuthContext";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import CustomerApp from "./pages/customer/CustomerApp";
import WaiterApp from "./pages/waiter/WaiterApp";
import KitchenApp from "./pages/kitchen/KitchenApp";
import ManageLayout from "./pages/manage/ManageLayout";
import Dashboard from "./pages/manage/Dashboard";
import Bills from "./pages/manage/Bills";
import Sessions from "./pages/manage/Sessions";
import MenuAdmin from "./pages/manage/MenuAdmin";
import TablesAdmin from "./pages/manage/TablesAdmin";
import StaffAdmin from "./pages/manage/StaffAdmin";
import Settings from "./pages/manage/Settings";
import AuditLog from "./pages/manage/AuditLog";
import PrintQr from "./pages/manage/PrintQr";

function App() {
  return (
    <div className="App">
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<Login />} />
            <Route path="/t/:qrToken" element={<CustomerApp />} />
            <Route path="/waiter" element={<RequireStaff perms={["tables.view_assigned", "tables.view_all"]}><WaiterApp /></RequireStaff>} />
            <Route path="/kitchen" element={<RequireStaff perms={["kitchen.view"]}><KitchenApp /></RequireStaff>} />
            <Route path="/manage" element={<RequireStaff perms={["reports.view", "menu.manage", "staff.manage", "settings.manage"]}><ManageLayout /></RequireStaff>}>
              <Route index element={<Dashboard />} />
              <Route path="sessions" element={<Sessions />} />
              <Route path="bills" element={<Bills />} />
              <Route path="menu" element={<MenuAdmin />} />
              <Route path="tables" element={<TablesAdmin />} />
              <Route path="staff" element={<StaffAdmin />} />
              <Route path="settings" element={<Settings />} />
              <Route path="audit" element={<AuditLog />} />
            </Route>
            <Route path="/print/qr" element={<RequireStaff perms={["tables.manage"]}><PrintQr /></RequireStaff>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AuthProvider>
      </BrowserRouter>
      <Toaster position="top-center" richColors />
    </div>
  );
}

export default App;
