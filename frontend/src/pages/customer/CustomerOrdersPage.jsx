import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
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
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#14171d]">My Print Orders</h1>
          <p className="mt-0.5 text-xs text-[#4b5262]">Orders placed while signed into your customer account.</p>
        </div>
        <button
          type="button"
          onClick={loadOrders}
          className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-xs font-semibold text-[#14171d] transition hover:bg-[#f6f4ee]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-[#fecaca] bg-[#fee2e2] p-3 text-sm font-medium text-[#991b1b]"
        >
          {error}
        </div>
      )}

      {loading && (
        <div className="mt-6 space-y-3">
          <div className="h-24 animate-pulse rounded-xl border border-[#dfdbd0] bg-white" />
          <div className="h-24 animate-pulse rounded-xl border border-[#dfdbd0] bg-white" />
        </div>
      )}

      {!loading && orders.length === 0 && (
        <div className="mt-6 rounded-xl border border-[#dfdbd0] bg-white p-8 text-center">
          <p className="text-sm font-medium text-[#14171d]">No orders recorded under this account yet.</p>
          <p className="mt-1 text-xs text-[#4b5262]">
            Open a shop counter using its Shop Code or QR link to upload and print a PDF.
          </p>
          <Link
            to="/"
            className="mt-4 inline-flex min-h-[42px] items-center rounded-lg bg-[#0f4c81] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0a3861]"
          >
            Enter a Shop Code
          </Link>
        </div>
      )}

      <div className="mt-6 space-y-3.5">
        {orders.map((o) => (
          <div key={o.order_id} className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-mono text-sm font-bold text-[#14171d]">
                  {o.order_code} ·{" "}
                  <Link to={`/shop/${o.shop_code}`} className="text-[#0f4c81] hover:underline">
                    {o.shop_code}
                  </Link>
                </p>
                <p className="mt-0.5 text-xs text-[#6b7280]">{new Date(o.created_at).toLocaleString()}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={o.payment_status} />
                {o.job_status && <StatusBadge status={o.job_status} />}
              </div>
            </div>
            <div className="mt-3 flex flex-wrap justify-between gap-2 border-t border-[#ede9df] pt-3 text-sm">
              <span className="text-[#4b5262]">
                {o.items?.[0]?.original_filename} ({o.items?.[0]?.selected_page_count} pages × {o.items?.[0]?.copies})
              </span>
              <span className="font-mono font-bold tabular-nums text-[#14171d]">
                {o.currency} {o.amount}
              </span>
            </div>
            {o.job_code && (
              <p className="mt-2 font-mono text-xs text-[#6b7280]">
                Job: <span className="font-semibold text-[#14171d]">{o.job_code}</span> · Txn: {o.transaction_id}
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
