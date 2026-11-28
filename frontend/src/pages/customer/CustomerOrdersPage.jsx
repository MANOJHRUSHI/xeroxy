import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api, getApiError } from "../../services/api";
import { StatusBadge } from "../../components/StatusBadge";

export function CustomerOrdersPage() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadOrders() {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/customer/my-orders");
      setOrders(res.data);
    } catch (err) {
      setError(getApiError(err, "Unable to fetch orders."));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadOrders();
  }, []);

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-slate-900">My Print Orders</h1>
        <button
          type="button"
          onClick={loadOrders}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && <div className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
      {loading && <p className="mt-6 text-sm text-slate-500">Loading your orders...</p>}
      {!loading && orders.length === 0 && (
        <div className="mt-6 rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
          No orders placed under this account yet. Scan a shop QR code to upload and print a PDF.
        </div>
      )}

      <div className="mt-6 space-y-4">
        {orders.map((o) => (
          <div key={o.order_id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-mono text-sm font-bold text-slate-900">
                  {o.order_code} · Shop {o.shop_code}
                </p>
                <p className="text-xs text-slate-500">{new Date(o.created_at).toLocaleString()}</p>
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge status={o.payment_status} />
                {o.job_status && <StatusBadge status={o.job_status} />}
              </div>
            </div>
            <div className="mt-3 flex flex-wrap justify-between gap-2 border-t border-slate-100 pt-3 text-sm">
              <span className="text-slate-700">
                {o.items?.[0]?.original_filename} ({o.items?.[0]?.selected_page_count} pages × {o.items?.[0]?.copies})
              </span>
              <span className="font-semibold text-slate-900">
                {o.currency} {o.amount}
              </span>
            </div>
            {o.job_code && (
              <p className="mt-2 text-xs text-slate-500">
                Job ID: <span className="font-mono font-semibold text-slate-700">{o.job_code}</span> · Txn:{" "}
                <span className="font-mono">{o.transaction_id}</span>
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
