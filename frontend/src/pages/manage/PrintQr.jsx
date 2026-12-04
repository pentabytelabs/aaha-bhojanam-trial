import { useEffect } from "react";
import { QRCodeSVG } from "qrcode.react";
import { Printer, ScanLine } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Spinner } from "../../components/shared";
import { staffApi } from "../../lib/api";
import { usePoll } from "../../hooks/usePoll";
import { useAuth } from "../../context/AuthContext";

function QrCard({ t, name }) {
  return (
    <div className="qr-card border-2 border-emerald-900 rounded-2xl overflow-hidden bg-white flex flex-col" data-testid={`print-qr-card-${t.label.toLowerCase()}`}>
      <div className="leaf-bg text-center py-3 px-4">
        <p className="font-display font-bold text-amber-300 text-lg leading-tight">{name}</p>
      </div>
      <div className="flex-1 flex flex-col items-center justify-center px-5 py-4 gap-3">
        <p className="text-xs font-bold uppercase tracking-widest text-amber-700">Table</p>
        <p className="font-display text-5xl font-extrabold -mt-2" data-testid={`print-qr-label-${t.label.toLowerCase()}`}>{t.label}</p>
        <div className="p-2 border border-stone-200 rounded-xl"><QRCodeSVG value={`${window.location.origin}/t/${t.qr_token}`} size={168} level="M" /></div>
        <p className="flex items-center gap-1.5 font-semibold text-stone-800"><ScanLine className="h-4 w-4 text-emerald-800" /> Scan to order & pay</p>
        <p className="text-[11px] text-stone-500 text-center leading-snug">Open your phone camera · Browse the menu · Verify your mobile · Order from your seat</p>
      </div>
      <p className="text-center text-[10px] text-stone-400 py-2 border-t border-dashed">Powered by AahaBhojanam</p>
    </div>
  );
}

export default function PrintQr() {
  const { restaurant } = useAuth();
  const q = usePoll(() => staffApi.get("/manage/tables").then((r) => r.data.filter((t) => t.active)), 0);
  useEffect(() => {
    if (!q.data?.length) return undefined;
    const id = setTimeout(() => window.print(), 600);
    return () => clearTimeout(id);
  }, [q.data]);
  return (
    <div className="min-h-screen bg-stone-100 print:bg-white">
      <div className="no-print sticky top-0 bg-white border-b px-6 py-3 flex items-center justify-between">
        <p className="font-display font-semibold">QR sheet · {q.data?.length || 0} active tables · A4, 4 cards per page</p>
        <Button onClick={() => window.print()} className="bg-amber-600 hover:bg-amber-700" data-testid="print-qr-print-button"><Printer className="h-4 w-4 mr-1" /> Print</Button>
      </div>
      {!q.data ? <div className="p-10"><Spinner /></div> : (
        <div className="qr-sheet grid grid-cols-2 gap-6 p-8 max-w-[210mm] mx-auto" data-testid="print-qr-sheet">
          {q.data.map((t) => <QrCard key={t.id} t={t} name={restaurant?.name} />)}
        </div>
      )}
    </div>
  );
}
