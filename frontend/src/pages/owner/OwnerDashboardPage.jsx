import { useEffect, useState } from "react";
import { Download, Plus, RefreshCw } from "lucide-react";
import { api, getApiError } from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { StatusBadge } from "../../components/StatusBadge";
import { ConfirmDialog } from "../../components/ConfirmDialog";

export function OwnerDashboardPage() {
  const { user } = useAuth();
  const isOwner = user?.role === "SHOP_OWNER";

  const [tab, setTab] = useState("overview");
  const [metrics, setMetrics] = useState(null);
  const [orders, setOrders] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [selectedJob, setSelectedJob] = useState(null);
  const [devices, setDevices] = useState([]);
  const [shop, setShop] = useState(null);
  const [pricing, setPricing] = useState(null);
  const [staff, setStaff] = useState([]);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [newDeviceName, setNewDeviceName] = useState("");
  const [newDevicePrinter, setNewDevicePrinter] = useState("");
  const [issuedDeviceCreds, setIssuedDeviceCreds] = useState(null);

  const [staffForm, setStaffForm] = useState({ full_name: "", email: "", mobile: "", password: "" });
  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "" });
  const [pendingAction, setPendingAction] = useState(null);

  async function loadAll() {
    setError("");
    try {
      const requests = [
        api.get("/owner/dashboard"),
        api.get("/owner/orders"),
        api.get("/owner/jobs"),
        api.get("/owner/devices"),
        api.get("/owner/shop"),
        api.get("/owner/pricing"),
      ];
      if (isOwner) requests.push(api.get("/owner/staff"));
      const [mRes, oRes, jRes, dRes, sRes, pRes, stRes] = await Promise.all(requests);
      setMetrics(mRes.data);
      setOrders(oRes.data);
      setJobs(jRes.data);
      setDevices(dRes.data);
      setShop(sRes.data);
      setPricing(pRes.data);
      if (stRes) setStaff(stRes.data);
    } catch (err) {
      setError(getApiError(err, "Failed to load shop dashboard."));
    }
  }

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOwner]);

  async function handleManualJobStatus(jobId, status) {
    setPendingAction(null);
    setError("");
    setNotice("");
    try {
      const res =
        status === "COMPLETED"
          ? await api.post(`/owner/jobs/${jobId}/complete`)
          : await api.patch(`/owner/jobs/${jobId}/status`, { status });
      setSelectedJob(res.data);
      setNotice(`Job ${res.data.job_code} updated to ${res.data.status}.`);
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Status update failed."));
    }
  }

  async function handleRegisterDevice(e) {
    e.preventDefault();
    setError("");
    setIssuedDeviceCreds(null);
    try {
      const res = await api.post("/agent/devices/register", {
        name: newDeviceName,
        selected_printer: newDevicePrinter || null,
      });
      setIssuedDeviceCreds(res.data);
      setNewDeviceName("");
      setNewDevicePrinter("");
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Device registration failed."));
    }
  }

  async function handleSavePricing(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await api.put("/owner/pricing", pricing);
      setNotice("Pricing updated successfully.");
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to save pricing."));
    }
  }

  async function handleSaveShop(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await api.put("/owner/shop", {
        name: shop.name,
        mobile: shop.mobile,
        address: shop.address,
        supports_a3: shop.supports_a3,
        supports_color: shop.supports_color,
        supports_duplex: shop.supports_duplex,
      });
      setNotice("Shop settings updated.");
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to update shop."));
    }
  }

  async function handleAddStaff(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await api.post("/owner/staff", staffForm);
      setStaffForm({ full_name: "", email: "", mobile: "", password: "" });
      setNotice("Staff account created.");
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to create staff."));
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await api.post("/auth/change-password", pwForm);
      setPwForm({ current_password: "", new_password: "" });
      setNotice("Password updated successfully.");
    } catch (err) {
      setError(getApiError(err, "Password change failed."));
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {shop?.name || "Shop Dashboard"}{" "}
            {shop?.shop_code && <span className="font-mono text-sm text-blue-600">({shop.shop_code})</span>}
          </h1>
          <p className="text-xs text-slate-500">Role: {user?.role}</p>
        </div>
        <button
          type="button"
          onClick={loadAll}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Data
        </button>
      </div>

      {/* Tabs */}
      <div className="mt-5 flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          ["overview", "Overview"],
          ["orders", "Orders"],
          ["queue", "Print Job Queue"],
          ["printers", "Printers & Agents"],
          ...(isOwner ? [["pricing", "Pricing"], ["settings", "Settings, QR & Staff"]] : []),
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-lg px-3.5 py-1.5 text-sm font-semibold ${
              tab === key ? "bg-blue-600 text-white" : "bg-white text-slate-700 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
      {notice && <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{notice}</div>}

      {/* Overview */}
      {tab === "overview" && metrics && (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Total Orders", metrics.total_orders],
            ["Today's Orders", metrics.todays_orders],
            ["Pending Print Jobs", metrics.pending_print_jobs],
            ["Completed Print Jobs", metrics.completed_print_jobs],
            ["Failed Print Jobs", metrics.failed_print_jobs],
            ["Today's Revenue (DEMO)", `${metrics.currency} ${metrics.todays_revenue}`],
            ["Total Revenue (DEMO)", `${metrics.currency} ${metrics.total_revenue}`],
            ["Online Print Agents", `${metrics.online_devices} / ${metrics.total_devices}`],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">{label}</p>
              <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
            </div>
          ))}
        </div>
      )}

      {/* Orders */}
      {tab === "orders" && (
        <div className="mt-6 overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Order</th>
                <th className="px-4 py-3">PDF &amp; Options</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Payment (Mode)</th>
                <th className="px-4 py-3">Print Job</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {orders.map((o) => (
                <tr key={o.order_id}>
                  <td className="px-4 py-3">
                    <div className="font-mono font-semibold text-slate-900">{o.order_code}</div>
                    <div className="text-xs text-slate-500">{new Date(o.created_at).toLocaleString()}</div>
                  </td>
                  <td className="px-4 py-3">
                    {o.items?.[0] && (
                      <div>
                        <div className="font-medium text-slate-800">{o.items[0].original_filename}</div>
                        <div className="text-xs text-slate-500">
                          {o.items[0].selected_page_count} pgs ({o.items[0].page_range_spec}) · {o.items[0].copies}x ·{" "}
                          {o.items[0].color_mode} · {o.items[0].duplex_mode} · {o.items[0].paper_size}
                        </div>
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 font-semibold">
                    {o.currency} {o.amount}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={o.payment_status} />
                    <div className="mt-1 text-xs text-slate-500 font-mono">{o.transaction_id || o.payment_mode}</div>
                  </td>
                  <td className="px-4 py-3">
                    {o.job_code ? (
                      <div>
                        <StatusBadge status={o.job_status} />
                        <div className="mt-1 text-xs font-mono text-slate-500">{o.job_code}</div>
                      </div>
                    ) : (
                      <span className="text-xs text-slate-400">Not queued</span>
                    )}
                  </td>
                </tr>
              ))}
              {orders.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    No customer orders yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Print Job Queue */}
      {tab === "queue" && (
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2 space-y-3">
            {jobs.map((j) => (
              <div
                key={j.id}
                onClick={() => setSelectedJob(j)}
                className={`cursor-pointer rounded-xl border p-4 bg-white shadow-xs transition ${
                  selectedJob?.id === j.id ? "border-blue-500 ring-2 ring-blue-500/20" : "border-slate-200 hover:border-slate-300"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono font-bold text-slate-900">{j.job_code}</span>
                    <span className="ml-2 text-xs text-slate-500">Retries: {j.retry_count}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    {j.status === "SUBMITTED_TO_SPOOLER" && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setPendingAction({
                            jobId: j.id,
                            status: "COMPLETED",
                            label: `Mark ${j.job_code} as completed`,
                          });
                        }}
                        className="rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-700"
                      >
                        Mark as completed
                      </button>
                    )}
                    <StatusBadge status={j.status} />
                  </div>
                </div>
                {j.items?.[0] && (
                  <p className="mt-2 text-sm text-slate-700">
                    {j.items[0].original_filename} · {j.items[0].selected_page_count} pages × {j.items[0].copies} copies (
                    {j.items[0].color_mode}, {j.items[0].duplex_mode}, {j.items[0].paper_size})
                  </p>
                )}
              </div>
            ))}
            {jobs.length === 0 && (
              <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
                Print queue is empty.
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs h-fit">
            <h2 className="font-bold text-slate-900">Job Details &amp; Actions</h2>
            {!selectedJob ? (
              <p className="mt-2 text-sm text-slate-500">Select a print job to inspect logs and update status.</p>
            ) : (
              <div className="mt-4 space-y-4 text-sm">
                <div>
                  <div className="font-mono font-bold text-slate-900">{selectedJob.job_code}</div>
                  <div className="mt-1">
                    <StatusBadge status={selectedJob.status} />
                  </div>
                  {selectedJob.failure_reason && (
                    <p className="mt-2 rounded bg-rose-50 p-2 text-xs text-rose-700">{selectedJob.failure_reason}</p>
                  )}
                </div>

                <div className="flex flex-wrap gap-2">
                  {(selectedJob.status === "SUBMITTED_TO_SPOOLER" ||
                    selectedJob.status === "NEEDS_MANUAL_CHECK") && (
                    <button
                      type="button"
                      onClick={() =>
                        setPendingAction({
                          jobId: selectedJob.id,
                          status: "COMPLETED",
                          label: "Confirm Physical Print Completed",
                        })
                      }
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                    >
                      Mark as completed
                    </button>
                  )}
                  {(selectedJob.status === "FAILED" || selectedJob.status === "NEEDS_MANUAL_CHECK") && (
                    <button
                      type="button"
                      onClick={() =>
                        setPendingAction({
                          jobId: selectedJob.id,
                          status: "QUEUED",
                          label: "Requeue Print Job",
                        })
                      }
                      className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
                    >
                      Retry Job
                    </button>
                  )}
                  {selectedJob.status === "QUEUED" && (
                    <button
                      type="button"
                      onClick={() =>
                        setPendingAction({
                          jobId: selectedJob.id,
                          status: "CANCELLED",
                          label: "Cancel Queued Job",
                          danger: true,
                        })
                      }
                      className="rounded-lg border border-rose-300 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                    >
                      Cancel Job
                    </button>
                  )}
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Status History</h3>
                  <div className="mt-2 space-y-2 max-h-64 overflow-y-auto">
                    {selectedJob.logs.map((l) => (
                      <div key={l.id} className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-xs">
                        <div className="flex justify-between font-semibold text-slate-800">
                          <span>{l.new_status}</span>
                          <span className="text-slate-400">{l.actor_type}</span>
                        </div>
                        <p className="mt-0.5 text-slate-600">{l.message}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Printers & Agents */}
      {tab === "printers" && (
        <div className="mt-6 space-y-6">
          {isOwner && (
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="font-bold text-slate-900">Register New Print Agent (Shop Windows PC)</h2>
              <form onSubmit={handleRegisterDevice} className="mt-3 flex flex-col gap-3 sm:flex-row">
                <input
                  type="text"
                  required
                  placeholder="Computer Name (e.g. Counter PC 1)"
                  value={newDeviceName}
                  onChange={(e) => setNewDeviceName(e.target.value)}
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="text"
                  placeholder="Preferred Printer (optional)"
                  value={newDevicePrinter}
                  onChange={(e) => setNewDevicePrinter(e.target.value)}
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  <Plus className="h-4 w-4" />
                  Register Agent
                </button>
              </form>

              {issuedDeviceCreds && (
                <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs space-y-3">
                  <p className="font-bold text-amber-900">
                    Save this configuration as <code className="font-mono">print-agent/config.yaml</code> now (the token is never shown again):
                  </p>
                  <pre className="overflow-x-auto rounded bg-slate-900 p-3 text-slate-100">
                    {`backend_url: "${window.location.origin}/api/v1"\ndevice_code: "${issuedDeviceCreds.device_code}"\ndevice_token: "${issuedDeviceCreds.device_token}"\ndefault_printer: "${issuedDeviceCreds.selected_printer || "Microsoft Print to PDF"}"\npoll_interval_seconds: 5\nheartbeat_interval_seconds: 30\ndownload_dir: "./downloads"\nlog_dir: "./logs"\nsimulated_output_dir: "./simulated_prints"\ntest_mode: true\nverify_tls: true\nrender_dpi: 300`}
                  </pre>
                  <button
                    type="button"
                    onClick={() => {
                      const yamlText = [
                        `backend_url: "http://127.0.0.1:8000/api/v1"`,
                        `device_code: "${issuedDeviceCreds.device_code}"`,
                        `device_token: "${issuedDeviceCreds.device_token}"`,
                        `default_printer: "${issuedDeviceCreds.selected_printer || "Microsoft Print to PDF"}"`,
                        `poll_interval_seconds: 5`,
                        `heartbeat_interval_seconds: 30`,
                        `download_dir: "./downloads"`,
                        `log_dir: "./logs"`,
                        `simulated_output_dir: "./simulated_prints"`,
                        `test_mode: true`,
                        `verify_tls: true`,
                        `render_dpi: 300`,
                      ].join("\n");
                      const blob = new Blob([yamlText], { type: "text/yaml" });
                      const url = URL.createObjectURL(blob);
                      const a = document.createElement("a");
                      a.href = url;
                      a.download = "config.yaml";
                      a.click();
                      URL.revokeObjectURL(url);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-amber-700 px-3.5 py-1.5 font-semibold text-white hover:bg-amber-800"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download config.yaml
                  </button>
                </div>
              )}
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            {devices.map((d) => (
              <div key={d.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="font-bold text-slate-900">{d.name}</div>
                    <div className="font-mono text-xs text-slate-500">{d.device_code}</div>
                  </div>
                  <StatusBadge status={d.status} />
                </div>
                <div className="mt-3 text-xs text-slate-600 space-y-1">
                  <p>Selected Printer: {d.selected_printer || "Default Windows Printer"}</p>
                  <p>
                    Last Seen: {d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : "Never connected"}
                  </p>
                  <div className="flex items-center justify-between pt-2">
                    <span>Account Active: {d.is_active ? "Yes" : "Disabled"}</span>
                    {isOwner && (
                      <button
                        type="button"
                        onClick={async () => {
                          await api.patch(`/owner/devices/${d.id}/toggle`);
                          await loadAll();
                        }}
                        className="rounded-lg border border-slate-300 px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        {d.is_active ? "Disable" : "Enable"}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Pricing */}
      {tab === "pricing" && pricing && isOwner && (
        <form onSubmit={handleSavePricing} className="mt-6 max-w-2xl rounded-xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <h2 className="text-lg font-bold text-slate-900">Configure Shop Pricing ({pricing.currency})</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            {[
              ["bw_per_page", "B&W Per Page"],
              ["color_per_page", "Color Per Page"],
              ["single_sided_fee", "Single-Sided Fee"],
              ["double_sided_fee", "Double-Sided Fee"],
              ["a4_surcharge_per_page", "A4 Surcharge / Page"],
              ["a3_surcharge_per_page", "A3 Surcharge / Page"],
              ["copy_handling_fee", "Copy Handling Fee / Copy"],
              ["minimum_order_amount", "Minimum Order Amount"],
            ].map(([field, label]) => (
              <div key={field}>
                <label className="block text-xs font-semibold text-slate-600">{label}</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={pricing[field]}
                  onChange={(e) => setPricing({ ...pricing, [field]: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            ))}
          </div>
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
          >
            Save Pricing
          </button>
        </form>
      )}

      {/* Settings, QR & Staff */}
      {tab === "settings" && shop && isOwner && (
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <div className="space-y-6">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="font-bold text-slate-900">Shop QR Code</h2>
              <div className="mt-4 flex flex-col items-center rounded-lg bg-slate-50 p-4 border border-slate-200">
                <img src={shop.qr_download_url} alt="Shop QR" className="h-40 w-40 rounded bg-white p-2" />
                <p className="mt-2 text-xs text-slate-500 break-all">{shop.qr_target_url}</p>
                <a
                  href={shop.qr_download_url}
                  download={`${shop.shop_code}_qr.png`}
                  className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download QR PNG
                </a>
              </div>
            </div>

            <form onSubmit={handleSaveShop} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
              <h2 className="font-bold text-slate-900">Shop Profile &amp; Capabilities</h2>
              <input
                type="text"
                value={shop.name}
                onChange={(e) => setShop({ ...shop, name: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="text"
                value={shop.mobile}
                onChange={(e) => setShop({ ...shop, mobile: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <textarea
                rows={2}
                value={shop.address}
                onChange={(e) => setShop({ ...shop, address: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <div className="flex flex-wrap gap-4 text-sm">
                <label className="inline-flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={shop.supports_color}
                    onChange={(e) => setShop({ ...shop, supports_color: e.target.checked })}
                  />
                  Color
                </label>
                <label className="inline-flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={shop.supports_duplex}
                    onChange={(e) => setShop({ ...shop, supports_duplex: e.target.checked })}
                  />
                  Duplex
                </label>
                <label className="inline-flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={shop.supports_a3}
                    onChange={(e) => setShop({ ...shop, supports_a3: e.target.checked })}
                  />
                  A3
                </label>
              </div>
              <button
                type="submit"
                className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
              >
                Save Settings
              </button>
            </form>
          </div>

          <div className="space-y-6">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
              <h2 className="font-bold text-slate-900">Staff Management</h2>
              <form onSubmit={handleAddStaff} className="grid gap-2.5 sm:grid-cols-2">
                <input
                  type="text"
                  required
                  placeholder="Staff Full Name"
                  value={staffForm.full_name}
                  onChange={(e) => setStaffForm({ ...staffForm, full_name: e.target.value })}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="tel"
                  required
                  placeholder="Mobile"
                  value={staffForm.mobile}
                  onChange={(e) => setStaffForm({ ...staffForm, mobile: e.target.value })}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="email"
                  required
                  placeholder="Staff Email"
                  value={staffForm.email}
                  onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="password"
                  required
                  minLength={8}
                  placeholder="Password (min 8)"
                  value={staffForm.password}
                  onChange={(e) => setStaffForm({ ...staffForm, password: e.target.value })}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  className="sm:col-span-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  Add Staff Member
                </button>
              </form>

              <div className="space-y-2">
                {staff.map((s) => (
                  <div key={s.staff_id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-sm">
                    <div>
                      <div className="font-medium text-slate-900">{s.full_name}</div>
                      <div className="text-xs text-slate-500">{s.email}</div>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.patch(`/owner/staff/${s.staff_id}/toggle`);
                        await loadAll();
                      }}
                      className={`rounded-lg px-3 py-1 text-xs font-semibold ${
                        s.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {s.is_active ? "Active (Disable)" : "Disabled (Enable)"}
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <form onSubmit={handleChangePassword} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
              <h2 className="font-bold text-slate-900">Change Password</h2>
              <input
                type="password"
                required
                placeholder="Current Password"
                value={pwForm.current_password}
                onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="New Password (min 8 chars)"
                value={pwForm.new_password}
                onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Update Password
              </button>
            </form>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(pendingAction)}
        title={pendingAction?.label || "Confirm Action"}
        message={`Proceed with updating job status to ${pendingAction?.status}?`}
        confirmLabel="Confirm Update"
        danger={pendingAction?.danger}
        onConfirm={() => handleManualJobStatus(pendingAction.jobId, pendingAction.status)}
        onCancel={() => setPendingAction(null)}
      />
    </div>
  );
}
