import { useState } from "react";
import { Spinner } from "../../components/shared";
import { staffApi } from "../../lib/api";
import { fmtDateTime } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";
import { PageHead } from "./ManageLayout";

const ENTITIES = ["", "session", "order", "bill", "payment", "menu_item", "category", "table", "user", "restaurant", "report"];

export default function AuditLog() {
  const [entity, setEntity] = useState("");
  const q = usePoll(() => staffApi.get("/manage/audit", { params: entity ? { entity } : {} }).then((r) => r.data), 15000, entity);
  return (
    <div>
      <PageHead eyebrow="Accountability" title="Audit log">
        <select className="h-9 border rounded-md px-2 text-sm bg-white" value={entity} onChange={(e) => setEntity(e.target.value)} data-testid="audit-entity-filter">
          {ENTITIES.map((e) => <option key={e} value={e}>{e || "All entities"}</option>)}
        </select>
      </PageHead>
      <div className="bg-white border border-amber-900/10 rounded-2xl overflow-x-auto">
        {!q.data ? <div className="p-6"><Spinner /></div> : (
          <table className="w-full text-sm" data-testid="audit-table">
            <thead><tr className="text-left text-xs uppercase tracking-wider text-stone-500 bg-amber-50/60"><th className="p-3">When</th><th>Actor</th><th>Action</th><th>Details</th><th>Reason</th></tr></thead>
            <tbody>
              {q.data.map((a) => (
                <tr key={a.id} className="border-t align-top" data-testid={`audit-row-${a.id}`}>
                  <td className="p-3 whitespace-nowrap">{fmtDateTime(a.created_at)}</td>
                  <td>{a.actor_name} <span className="text-[10px] uppercase text-stone-400">{a.actor_type}</span></td>
                  <td className="num text-xs font-semibold">{a.action}</td>
                  <td className="text-xs text-stone-600 max-w-md break-words">{Object.entries(a.details || {}).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</td>
                  <td className="text-xs text-orange-800">{a.reason || ""}</td>
                </tr>
              ))}
              {!q.data.length && <tr><td colSpan={5} className="p-6 text-stone-500">No entries.</td></tr>}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
