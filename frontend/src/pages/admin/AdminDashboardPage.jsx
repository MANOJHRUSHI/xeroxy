import { useEffect, useMemo, useState } from "react";
import { RefreshCw, Search, Trash2 } from "lucide-react";
import { api, getApiError } from "../../services/api";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { StatusBadge } from "../../components/StatusBadge";

export function AdminDashboardPage() {
  const [tab, setTab] = useState("overview");
  const [loading, setLoading] = useState(true);
  const [overview, setOverview] = useState(null);
  const [shops, setShops] = useState([]);
  const [devices, setDevices] = useState([]);
  const [errors, setErrors] = useState([]);
  const [logs, setLogs] = useState([]);
  const [shopSearch, setShopSearch] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [shopToDelete, setShopToDelete] = useState(null);
  const [forceDeleteShop, setForceDeleteShop] = useState(null);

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
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  const filteredShops = useMemo(() => {
    const q = shopSearch.trim().toLowerCase();
    if (!q) return shops;
    return shops.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        s.shop_code.toLowerCase().includes(q) ||
        s.email.toLowerCase().includes(q)
    );
  }, [shops, shopSearch]);

  async function toggleShopStatus(shop) {
    setError("");
    setNotice("");
    try {
      await api.patch(`/admin/shops/${shop.id}/status`, { is_active: !shop.is_active });
      setNotice(`Shop ${shop.shop_code} ${!shop.is_active ? "activated" : "deactivated"}.`);
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to update shop status."));
    }
  }

  async function cycleSubscription(shop) {
    const nextStatus = shop.subscription_status === "ACTIVE" ? "SUSPENDED" : "ACTIVE";
    const nextPlan = nextStatus === "ACTIVE" ? "PRO_MONTHLY" : shop.subscription_plan;
    setError("");
    setNotice("");
    try {
      await api.patch(`/admin/shops/${shop.id}/subscription`, {
        plan_name: nextPlan,
        status: nextStatus,
      });
      setNotice(`Subscription for ${shop.shop_code} set to ${nextStatus}.`);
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

  async function handleDeleteShop(shop, force = false) {
    setShopToDelete(null);
    setForceDeleteShop(null);
    setError("");
    setNotice("");
    try {
      const res = await api.delete(`/admin/shops/${shop.id}`, {
        params: force ? { force: true } : undefined,
      });
      setNotice(res.data?.message || `Removed ${shop.shop_code}.`);
      await loadAll();
    } catch (err) {
      if (err?.response?.status === 409 && !force) {
        setForceDeleteShop({ shop, detail: getApiError(err) });
      } else {
        setError(getApiError(err, "Failed to remove shop."));
      }
    }
  }

  const tabs = [
    ["overview", "Overview"],
    ["shops", `Shops & Subscriptions (${shops.length})`],
    ["devices", `All Print Agents (${devices.length})`],
    ["logs", `Errors (${errors.length}) & Audit Logs`],
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#14171d]">Super Admin Console</h1>
          <p className="mt-0.5 text-xs text-[#4b5262]">
            System-wide shops, print agents, subscriptions, and retention cleanup
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={runRetentionCleanup}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-xs font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Run File Retention Cleanup
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-[#0f4c81] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#0a3861]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap gap-1.5 border-b border-[#dfdbd0] pb-3" role="tablist">
        {tabs.map(([k, label]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={tab === k}
            onClick={() => setTab(k)}
            className={`min-h-[38px] rounded-lg px-3.5 py-1.5 text-sm font-semibold transition ${
              tab === k
                ? "bg-[#0f4c81] text-white"
                : "border border-[#dfdbd0] bg-white text-[#4b5262] hover:bg-[#ede9df]/60 hover:text-[#14171d]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {error && (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-[#fecaca] bg-[#fee2e2] p-3 text-sm font-medium text-[#991b1b]"
        >
          {error}
        </div>
      )}
      {notice && (
        <div
          role="status"
          className="mt-4 rounded-lg border border-[#bbf7d0] bg-[#dcfce7] p-3 text-sm font-medium text-[#166534]"
        >
          {notice}
        </div>
      )}

      {loading && (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="h-24 animate-pulse rounded-xl border border-[#dfdbd0] bg-white" />
          ))}
        </div>
      )}

      {!loading && tab === "overview" && overview && (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Active / Total Shops", `${overview.active_shops} / ${overview.total_shops}`],
            ["Online / Total Agents", `${overview.online_devices} / ${overview.total_devices}`],
            ["Total Print Jobs", overview.total_jobs],
            ["Queued Jobs", overview.queued_jobs],
            ["Completed Jobs", overview.completed_jobs],
            ["Failed Jobs", overview.failed_jobs],
            ["Demo Revenue (Total)", `INR ${overview.total_revenue}`],
            ["System Health", `DB: ${overview.database_status} · ${overview.payment_mode}`],
          ].map(([label, val]) => (
            <div key={label} className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">{label}</p>
              <p className="mt-2 font-mono text-xl font-bold tabular-nums text-[#14171d]">{val}</p>
            </div>
          ))}
        </div>
      )}

      {!loading && tab === "shops" && (
        <div className="mt-6 space-y-4">
          <div className="relative max-w-sm">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#6b7280]" />
            <input
              type="search"
              value={shopSearch}
              onChange={(e) => setShopSearch(e.target.value)}
              placeholder="Search shop name, code, or email..."
              className="min-h-[42px] w-full rounded-lg border border-[#c8c2b4] bg-white pl-9 pr-3 text-sm focus:border-[#0f4c81] focus:outline-none"
            />
          </div>

          <div className="overflow-x-auto rounded-xl border border-[#dfdbd0] bg-white shadow-xs">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#dfdbd0] bg-[#ede9df]/60 text-[11px] font-semibold uppercase tracking-wider text-[#4b5262]">
                <tr>
                  <th className="px-4 py-3">Shop</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Subscription</th>
                  <th className="px-4 py-3">Devices / Jobs</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ede9df]">
                {filteredShops.map((s) => (
                  <tr key={s.id} className="hover:bg-[#f6f4ee]/60">
                    <td className="px-4 py-3">
                      <div className="font-bold text-[#14171d]">
                        {s.name}{" "}
                        <span className="font-mono text-xs text-[#0f4c81]">({s.shop_code})</span>
                      </div>
                      <div className="text-xs text-[#4b5262]">
                        {s.email} · {s.mobile}
                      </div>
                      <div className="text-xs text-[#6b7280]">{s.address}</div>
                      <div className="mt-1 text-[11px] text-[#6b7280]">
                        {s.supports_color ? "Color" : "B&W only"} · {s.supports_duplex ? "Duplex" : "Single"} ·{" "}
                        {s.supports_a3 ? "A3+A4" : "A4"}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={s.is_active ? "ACTIVE" : "SUSPENDED"} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={s.subscription_status} />
                      <div className="mt-1 font-mono text-xs text-[#6b7280]">{s.subscription_plan}</div>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs tabular-nums text-[#4b5262]">
                      {s.device_count} device(s) · {s.job_count} job(s)
                    </td>
                    <td className="px-4 py-3 space-x-2 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => toggleShopStatus(s)}
                        className="min-h-[34px] rounded-lg border border-[#c8c2b4] bg-white px-2.5 py-1 text-xs font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
                      >
                        {s.is_active ? "Deactivate" : "Activate"}
                      </button>
                      <button
                        type="button"
                        onClick={() => cycleSubscription(s)}
                        className="min-h-[34px] rounded-lg border border-[#bdd3e8] bg-[#eaf1f8] px-2.5 py-1 text-xs font-semibold text-[#0f4c81] hover:bg-[#d6e4f2]"
                      >
                        {s.subscription_status === "ACTIVE" ? "Suspend Sub" : "Activate Sub"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setShopToDelete(s)}
                        className="min-h-[34px] rounded-lg border border-[#fecaca] bg-[#fee2e2]/60 px-2.5 py-1 text-xs font-semibold text-[#991b1b] hover:bg-[#fee2e2]"
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
                {filteredShops.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center text-[#6b7280]">
                      No shops found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {!loading && tab === "devices" && (
        <div className="mt-6 overflow-x-auto rounded-xl border border-[#dfdbd0] bg-white shadow-xs">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[#dfdbd0] bg-[#ede9df]/60 text-[11px] font-semibold uppercase tracking-wider text-[#4b5262]">
              <tr>
                <th className="px-4 py-3">Device</th>
                <th className="px-4 py-3">Shop</th>
                <th className="px-4 py-3">Printer</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Seen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ede9df]">
              {devices.map((d) => (
                <tr key={d.id} className="hover:bg-[#f6f4ee]/60">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-[#14171d]">{d.name}</div>
                    <div className="font-mono text-xs text-[#6b7280]">{d.device_code}</div>
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {d.shop_name} <span className="font-mono">({d.shop_code})</span>
                  </td>
                  <td className="px-4 py-3 text-xs text-[#4b5262]">{d.selected_printer || "Default"}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={d.status} />
                  </td>
                  <td className="px-4 py-3 text-xs text-[#6b7280]">
                    {d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : "Never"}
                  </td>
                </tr>
              ))}
              {devices.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-[#6b7280]">
                    No print agents registered across any shop yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {!loading && tab === "logs" && (
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
            <h2 className="font-bold text-[#14171d]">Failed / Manual-Check Print Jobs</h2>
            <div className="mt-3 space-y-2">
              {errors.map((e) => (
                <div key={e.id} className="rounded-lg border border-[#fecaca] bg-[#fee2e2]/45 p-3 text-xs">
                  <div className="flex justify-between font-semibold">
                    <span className="font-mono text-[#14171d]">{e.job_code}</span>
                    <StatusBadge status={e.status} />
                  </div>
                  <p className="mt-1 text-[#991b1b]">{e.failure_reason || "Manual inspection required."}</p>
                </div>
              ))}
              {errors.length === 0 && <p className="text-sm text-[#6b7280]">No job errors reported.</p>}
            </div>
          </div>

          <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
            <h2 className="font-bold text-[#14171d]">Recent Audit Logs</h2>
            <div className="mt-3 space-y-2 max-h-96 overflow-y-auto">
              {logs.map((l) => (
                <div key={l.id} className="rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-3 text-xs">
                  <div className="flex justify-between font-semibold text-[#14171d]">
                    <span className="font-mono">{l.action}</span>
                    <span className="text-[#6b7280]">{new Date(l.created_at).toLocaleString()}</span>
                  </div>
                  <p className="mt-0.5 font-mono text-[#4b5262]">
                    {l.resource_type} {l.resource_id ? `(${l.resource_id})` : ""}
                  </p>
                </div>
              ))}
              {logs.length === 0 && <p className="text-sm text-[#6b7280]">No audit log entries yet.</p>}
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
        onConfirm={() => handleDeleteShop(shopToDelete, false)}
        onCancel={() => setShopToDelete(null)}
      />

      <ConfirmDialog
        open={Boolean(forceDeleteShop)}
        title={`Force Remove ${forceDeleteShop?.shop?.shop_code || ""}?`}
        message={`${forceDeleteShop?.detail || ""} Force deleting will mark active paid job payments as REFUND_PENDING and permanently remove the shop.`}
        confirmLabel="Force Remove Shop"
        danger
        onConfirm={() => handleDeleteShop(forceDeleteShop.shop, true)}
        onCancel={() => setForceDeleteShop(null)}
      />
    </div>
  );
}
