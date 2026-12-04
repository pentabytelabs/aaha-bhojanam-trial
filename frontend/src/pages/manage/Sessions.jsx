import { useState } from "react";
import { Link } from "react-router-dom";
import { StatusPill, Spinner } from "../../components/shared";
import { staffApi } from "../../lib/api";
import { fmtDateTime } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";
import { PageHead } from "./ManageLayout";

export default function Sessions() {
  const [state, setState] = useState("open");
  const q = usePoll(() => staffApi.get("/manage/sessions", { params: { state } }).then((r) => r.data), 8000, state);
  return (
    <div>
      <PageHead eyebrow="Operations" title="Dining sessions">
        {["open", "closed"].map((s) => (
          <button key={s} onClick={() => setState(s)} className={`px-3 py-1.5 rounded-full text-sm capitalize ${state === s ? "bg-stone-900 text-white" : "bg-white border"}`} data-testid={`sessions-tab-${s}`}>{s}</button>
        ))}
      </PageHead>
      <div className="bg-white border border-amber-900/10 rounded-2xl overflow-x-auto">
        {!q.data ? <div className="p-6"><Spinner /></div> : (
          <table className="w-full text-sm" data-testid="sessions-table">
            <thead><tr className="text-left text-xs uppercase tracking-wider text-stone-500 bg-amber-50/60"><th className="p-3">#</th><th>Table</th><th>Guest</th><th>Waiter</th><th>Orders</th><th>Status</th><th>Opened</th><th>Closed</th><th></th></tr></thead>
            <tbody>
              {q.data.map((s) => (
                <tr key={s.id} className="border-t" data-testid={`session-row-${s.session_no}`}>
                  <td className="p-3 num">{s.session_no}</td><td className="font-semibold">{s.table_label}</td><td>{s.label}</td><td>{s.waiter_name || "—"}</td>
                  <td className="num">{s.orders_count}</td><td><StatusPill status={s.status} />{s.closure_reason && <p className="text-[11px] text-orange-700">{s.closure_reason}</p>}</td>
                  <td>{fmtDateTime(s.created_at)}</td><td>{fmtDateTime(s.closed_at)}</td>
                  <td>{s.is_open && <Link className="text-amber-700 font-semibold" to={`/waiter?table=${s.table_id}&session=${s.id}`} data-testid={`session-open-link-${s.session_no}`}>Open</Link>}</td>
                </tr>
              ))}
              {!q.data.length && <tr><td colSpan={9} className="p-6 text-stone-500">No {state} sessions.</td></tr>}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
