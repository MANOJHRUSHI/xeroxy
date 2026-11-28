import { useEffect, useState } from "react";
import { RefreshCw, Trash2 } from "lucide-react";
import { api, getApiError } from "../../services/api";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { StatusBadge } from "../../components/StatusBadge";

export function AdminDashboardPage() {
  const [tab, setTab] = useState("overview");
  const [overview, setOverview] = useState(null);
  const [shops, setShops] = useState([]);
  const [devices, setDevices] = useState([]);
  const [errors, setErrors] = useState([]);
  const [logs, setLogs] = useState([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [shopToDelete, setShopToDelete] = useState(null);

  async function loadAll() {
    setError("");
    try {
      const [ov, sh, dv, er, lg] = await Promise.all([
        api.get("/admin/overview"),
        api.get("/admin/shops"),
        api.get("/admin/devices"),
        api.get("/admin/errors"),
        api.get("/admin/audit-logs"),
      ]);
      setOverview(ov.data);
      setShops(sh.data);
      setDevices(dv.data);
      setErrors(er.data);
      setLogs(lg.data);
    } catch (err) {
      setError(getApiError(err, "Failed to load admin console."));
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function toggleShopStatus(shop) {
    setError("");
    try {
      await api.patch(`/admin/shops/${shop.id}/status`, { is_active: !shop.is_active });
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to update shop status."));
    }
  }

  async function cycleSubscription(shop) {
    const nextStatus = shop.subscription_status === "ACTIVE" ? "SUSPENDED" : "ACTIVE";
    const nextPlan = nextStatus === "ACTIVE" ? "PRO_MONTHLY" : shop.subscription_plan;
    setError("");
    try {
      await api.patch(`/admin/shops/${shop.id}/subscription`, {
        plan_name: nextPlan,
        status: nextStatus,
      });
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to update subscription."));
    }
  }

  async function runRetentionCleanup() {
    setError("");
    setNotice("");
    try {
      const res = await api.post("/admin/retention/cleanup");
      setNotice(
        `Cleaned ${res.data.expired_items_cleaned} expired PDF(s), freeing ${res.data.freed_bytes} bytes.`
      );
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Retention cleanup failed."));
    }
  }

  async function handleDeleteShop(shop) {
    setShopToDelete(null);
    setError("");
    setNotice("");
    try {
      const res = await api.delete(`/admin/shops/${shop.id}`);
      setNotice(res.data?.message || `Removed ${shop.shop_code}.`);
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to remove shop."));
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Super Admin Console</h1>
          <p className="text-xs text-slate-500">System-wide shops, print agents, payments, subscriptions, and health</p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={runRetentionCleanup}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Run File Retention Cleanup
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          ["overview", "Overview"],
          ["shops", "Shops & Subscriptions"],
          ["devices", "All Print Agents"],
          ["logs", "Errors & Audit Logs"],
        ].map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setTab(k)}
            className={`rounded-lg px-3.5 py-1.5 text-sm font-semibold ${
              tab === k ? "bg-blue-600 text-white" : "bg-white text-slate-700 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
      {notice && <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{notice}</div>}

      {tab === "overview" && overview && (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Active / Total Shops", `${overview.active_shops} / ${overview.total_shops}`],
            ["Online / Total Agents", `${overview.online_devices} / ${overview.total_devices}`],
            ["Total Print Jobs", overview.total_jobs],
            ["Queued Jobs", overview.queued_jobs],
            ["Completed Jobs", overview.completed_jobs],
            ["Failed Jobs", overview.failed_jobs],
            ["Demo Revenue (Total)", `INR ${overview.total_revenue}`],
            ["System Health", `DB: ${overview.database_status} · Pay: ${overview.payment_mode}`],
          ].map(([label, val]) => (
            <div key={label} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
              <p className="mt-2 text-xl font-bold text-slate-900">{val}</p>
            </div>
          ))}
        </div>
      )}

      {tab === "shops" && (
        <div className="mt-6 overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Shop</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Subscription</th>
                <th className="px-4 py-3">Devices / Jobs</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shops.map((s) => (
                <tr key={s.id}>
                  <td className="px-4 py-3">
                    <div className="font-bold text-slate-900">
                      {s.name} <span className="font-mono text-xs text-blue-600">({s.shop_code})</span>
                    </div>
                    <div className="text-xs text-slate-500">{s.email} · {s.mobile}</div>
                    <div className="text-xs text-slate-400">{s.address}</div>
                    <div className="mt-1 text-[11px] text-slate-500">
                      {s.supports_color ? "Color" : "B&W only"} · {s.supports_duplex ? "Duplex" : "Single"} · {s.supports_a3 ? "A3+A4" : "A4"}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={s.is_active ? "ACTIVE" : "SUSPENDED"} />
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={s.subscription_status} />
                    <div className="mt-1 text-xs text-slate-500">{s.subscription_plan}</div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {s.device_count} device(s) · {s.job_count} job(s)
                  </td>
                  <td className="px-4 py-3 space-x-2 whitespace-nowrap">
                    <button
                      type="button"
                      onClick={() => toggleShopStatus(s)}
                      className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-semibold hover:bg-slate-50"
                    >
                      {s.is_active ? "Deactivate" : "Activate"}
                    </button>
                    <button
                      type="button"
                      onClick={() => cycleSubscription(s)}
                      className="rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700 hover:bg-blue-100"
                    >
                      {s.subscription_status === "ACTIVE" ? "Suspend Sub" : "Activate Sub"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setShopToDelete(s)}
                      className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                    >
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "devices" && (
        <div className="mt-6 overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Device</th>
                <th className="px-4 py-3">Shop</th>
                <th className="px-4 py-3">Printer</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Seen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {devices.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{d.name}</div>
                    <div className="font-mono text-xs text-slate-500">{d.device_code}</div>
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {d.shop_name} ({d.shop_code})
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">{d.selected_printer || "Default"}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={d.status} />
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : "Never"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "logs" && (
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="font-bold text-slate-900">Failed / Manual-Check Print Jobs</h2>
            <div className="mt-3 space-y-2">
              {errors.map((e) => (
                <div key={e.id} className="rounded-lg border border-rose-100 bg-rose-50/60 p-3 text-xs">
                  <div className="flex justify-between font-semibold">
                    <span className="font-mono">{e.job_code}</span>
                    <StatusBadge status={e.status} />
                  </div>
                  <p className="mt-1 text-rose-800">{e.failure_reason || "Manual inspection required."}</p>
                </div>
              ))}
              {errors.length === 0 && <p className="text-sm text-slate-500">No job errors reported.</p>}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="font-bold text-slate-900">Recent Audit Logs</h2>
            <div className="mt-3 space-y-2 max-h-96 overflow-y-auto">
              {logs.map((l) => (
                <div key={l.id} className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs">
                  <div className="flex justify-between font-semibold text-slate-800">
                    <span>{l.action}</span>
                    <span className="text-slate-400">{new Date(l.created_at).toLocaleString()}</span>
                  </div>
                  <p className="mt-0.5 text-slate-500">
                    {l.resource_type} {l.resource_id ? `(${l.resource_id})` : ""}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
      <ConfirmDialog
        open={Boolean(shopToDelete)}
        title={`Remove Shop ${shopToDelete?.shop_code || ""}?`}
        message={`This permanently deletes ${shopToDelete?.name || "this shop"}, its owner/staff accounts, devices, QR code, orders, and print jobs.`}
        confirmLabel="Remove Shop"
        danger
        onConfirm={() => handleDeleteShop(shopToDelete)}
        onCancel={() => setShopToDelete(null)}
      />
    </div>
  );
}
