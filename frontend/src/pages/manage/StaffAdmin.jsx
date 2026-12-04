import { useState } from "react";
import { toast } from "sonner";
import { Plus, KeyRound, Pencil } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../../components/ui/dialog";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Switch } from "../../components/ui/switch";
import { Spinner } from "../../components/shared";
import { staffApi, errMsg } from "../../lib/api";
import { usePoll } from "../../hooks/usePoll";
import { useAuth } from "../../context/AuthContext";
import { PageHead } from "./ManageLayout";

const ROLES = ["waiter", "kitchen", "manager", "admin"];

function NewStaff({ onClose, onSaved, isAdmin }) {
  const [f, setF] = useState({ name: "", email: "", password: "", role: "waiter", phone: "" });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      await staffApi.post("/manage/staff", { ...f, phone: f.phone || null });
      toast.success("Staff account created");
      onSaved();
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-sm" data-testid="new-staff-dialog">
        <DialogHeader><DialogTitle>Add staff member</DialogTitle></DialogHeader>
        {["name", "email", "phone"].map((k) => <Input key={k} placeholder={k[0].toUpperCase() + k.slice(1)} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`new-staff-${k}`} />)}
        <Input type="password" placeholder="Temporary password (min 8)" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} data-testid="new-staff-password" />
        <select className="h-10 border rounded-md px-2 bg-white" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })} data-testid="new-staff-role">
          {ROLES.filter((r) => isAdmin || r !== "admin").map((r) => <option key={r}>{r}</option>)}
        </select>
        <DialogFooter><Button disabled={busy} onClick={save} className="bg-amber-600 hover:bg-amber-700" data-testid="new-staff-save-button">{busy && <Spinner />} Create</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function EditStaff({ u, perms, onClose, onSaved, isAdmin }) {
  const [f, setF] = useState({ name: u.name, role: u.role, active: u.active, phone: u.phone || "", extra_perms: u.extra_perms || [], revoked_perms: u.revoked_perms || [] });
  const [pw, setPw] = useState("");
  const base = perms.roles[f.role] || [];
  const has = (p) => (base.includes(p) && !f.revoked_perms.includes(p)) || f.extra_perms.includes(p);
  const toggle = (p) => {
    const on = has(p);
    if (base.includes(p)) setF({ ...f, revoked_perms: on ? [...f.revoked_perms, p] : f.revoked_perms.filter((x) => x !== p), extra_perms: f.extra_perms.filter((x) => x !== p) });
    else setF({ ...f, extra_perms: on ? f.extra_perms.filter((x) => x !== p) : [...f.extra_perms, p] });
  };
  const save = async () => {
    try {
      await staffApi.put(`/manage/staff/${u.id}`, { ...f, phone: f.phone || null });
      toast.success("Staff updated");
      onSaved();
    } catch (e) {
      toast.error(errMsg(e));
    }
  };
  const resetPw = async () => {
    try {
      await staffApi.post(`/manage/staff/${u.id}/reset-password`, { password: pw });
      toast.success("Password reset");
      setPw("");
    } catch (e) {
      toast.error(errMsg(e));
    }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="edit-staff-dialog">
        <DialogHeader><DialogTitle>{u.name} · {u.email}</DialogTitle></DialogHeader>
        <div className="grid sm:grid-cols-3 gap-3">
          <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="edit-staff-name" />
          <select className="h-10 border rounded-md px-2 bg-white" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value, extra_perms: [], revoked_perms: [] })} data-testid="edit-staff-role">
            {ROLES.filter((r) => isAdmin || r !== "admin").map((r) => <option key={r}>{r}</option>)}
          </select>
          <label className="flex items-center gap-2 text-sm"><Switch checked={f.active} onCheckedChange={(v) => setF({ ...f, active: v })} data-testid="edit-staff-active" /> Active</label>
        </div>
        <Label className="mt-2">Permissions <span className="text-stone-400 font-normal">(role defaults pre-checked; changes are overrides)</span></Label>
        <div className="grid sm:grid-cols-2 gap-1.5">
          {perms.all.filter((p) => isAdmin || p !== "settings.manage").map((p) => (
            <label key={p} className="flex items-center gap-2 text-sm border rounded-md px-2 py-1.5">
              <input type="checkbox" className="accent-amber-600" checked={has(p)} onChange={() => toggle(p)} data-testid={`perm-${p.replace(".", "-")}`} />
              <span className="num text-xs">{p}</span>{!base.includes(p) && has(p) && <span className="text-[10px] text-emerald-700 font-bold">EXTRA</span>}{base.includes(p) && !has(p) && <span className="text-[10px] text-orange-700 font-bold">REVOKED</span>}
            </label>
          ))}
        </div>
        <div className="flex gap-2 items-center border-t pt-3">
          <Input type="password" placeholder="New password (min 8)" value={pw} onChange={(e) => setPw(e.target.value)} className="max-w-xs" data-testid="edit-staff-new-password" />
          <Button variant="outline" disabled={pw.length < 8} onClick={resetPw} data-testid="edit-staff-reset-password"><KeyRound className="h-4 w-4 mr-1" /> Reset password</Button>
        </div>
        <DialogFooter><Button onClick={save} className="bg-amber-600 hover:bg-amber-700" data-testid="edit-staff-save-button">Save changes</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function StaffAdmin() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const staff = usePoll(() => staffApi.get("/manage/staff").then((r) => r.data), 0);
  const perms = usePoll(() => staffApi.get("/manage/permissions").then((r) => r.data), 0);
  const [adding, setAdding] = useState(false);
  const [edit, setEdit] = useState(null);
  return (
    <div>
      <PageHead eyebrow="People" title="Staff & roles">
        <Button onClick={() => setAdding(true)} className="bg-amber-600 hover:bg-amber-700" data-testid="staff-add-button"><Plus className="h-4 w-4 mr-1" /> Add staff</Button>
      </PageHead>
      <div className="bg-white border border-amber-900/10 rounded-2xl overflow-x-auto">
        {!staff.data ? <div className="p-6"><Spinner /></div> : (
          <table className="w-full text-sm" data-testid="staff-table">
            <thead><tr className="text-left text-xs uppercase tracking-wider text-stone-500 bg-amber-50/60"><th className="p-3">Name</th><th>Email</th><th>Role</th><th>Status</th><th>Permissions</th><th></th></tr></thead>
            <tbody>
              {staff.data.map((s) => (
                <tr key={s.id} className="border-t" data-testid={`staff-row-${s.email}`}>
                  <td className="p-3 font-medium">{s.name}</td><td>{s.email}</td><td className="capitalize">{s.role}</td>
                  <td>{s.active ? <span className="text-emerald-700 font-semibold">Active</span> : <span className="text-stone-400">Deactivated</span>}</td>
                  <td className="text-xs text-stone-500">{s.perms.length} granted{(s.extra_perms?.length || s.revoked_perms?.length) ? " · custom" : ""}</td>
                  <td>{(isAdmin || s.role !== "admin") && <button onClick={() => setEdit(s)} className="p-1.5 hover:bg-amber-50 rounded" data-testid={`staff-edit-${s.email}`}><Pencil className="h-4 w-4" /></button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {adding && <NewStaff isAdmin={isAdmin} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); staff.reload(); }} />}
      {edit && perms.data && <EditStaff u={edit} perms={perms.data} isAdmin={isAdmin} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); staff.reload(); }} />}
    </div>
  );
}
