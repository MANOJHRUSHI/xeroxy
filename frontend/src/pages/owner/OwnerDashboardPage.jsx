import { useEffect, useMemo, useState } from "react";
import { Check, Copy, Download, ExternalLink, Plus, RefreshCw, Search } from "lucide-react";
import { api, getApiError } from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { StatusBadge } from "../../components/StatusBadge";
import { ConfirmDialog } from "../../components/ConfirmDialog";

export function OwnerDashboardPage() {
  const { user } = useAuth();
  const isOwner = user?.role === "SHOP_OWNER";

  const [tab, setTab] = useState("overview");
  const [loading, setLoading] = useState(true);
  const [metrics, setMetrics] = useState(null);
  const [orders, setOrders] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [selectedJob, setSelectedJob] = useState(null);
  const [devices, setDevices] = useState([]);
  const [shop, setShop] = useState(null);
  const [pricing, setPricing] = useState(null);
  const [staff, setStaff] = useState([]);

  const [orderSearch, setOrderSearch] = useState("");
  const [jobFilter, setJobFilter] = useState("ALL");
  const [jobSearch, setJobSearch] = useState("");

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [newDeviceName, setNewDeviceName] = useState("");
  const [newDevicePrinter, setNewDevicePrinter] = useState("");
  const [issuedDeviceCreds, setIssuedDeviceCreds] = useState(null);
  const [agentTestModeYaml, setAgentTestModeYaml] = useState(false);
  const [copiedYaml, setCopiedYaml] = useState(false);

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

      setSelectedJob((prev) => {
        if (!prev) return null;
        return jRes.data.find((item) => item.id === prev.id) || null;
      });
    } catch (err) {
      setError(getApiError(err, "Failed to load shop dashboard."));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOwner]);

  const filteredOrders = useMemo(() => {
    const q = orderSearch.trim().toLowerCase();
    if (!q) return orders;
    return orders.filter(
      (o) =>
        o.order_code.toLowerCase().includes(q) ||
        (o.job_code || "").toLowerCase().includes(q) ||
        (o.items?.[0]?.original_filename || "").toLowerCase().includes(q)
    );
  }, [orders, orderSearch]);

  const filteredJobs = useMemo(() => {
    const q = jobSearch.trim().toLowerCase();
    return jobs.filter((j) => {
      if (jobFilter !== "ALL" && j.status !== jobFilter) return false;
      if (!q) return true;
      return (
        j.job_code.toLowerCase().includes(q) ||
        (j.items?.[0]?.original_filename || "").toLowerCase().includes(q)
      );
    });
  }, [jobs, jobFilter, jobSearch]);

  const generatedYaml = useMemo(() => {
    if (!issuedDeviceCreds) return "";
    return [
      `backend_url: "http://127.0.0.1:8000/api/v1"`,
      `device_code: "${issuedDeviceCreds.device_code}"`,
      `device_token: "${issuedDeviceCreds.device_token}"`,
      `default_printer: "${issuedDeviceCreds.selected_printer || "Microsoft Print to PDF"}"`,
      `poll_interval_seconds: 5`,
      `heartbeat_interval_seconds: 30`,
      `download_dir: "./downloads"`,
      `log_dir: "./logs"`,
      `simulated_output_dir: "./simulated_prints"`,
      `test_mode: ${agentTestModeYaml ? "true" : "false"}`,
      `verify_tls: true`,
      `render_dpi: 300`,
    ].join("\n");
  }, [issuedDeviceCreds, agentTestModeYaml]);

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
    setNotice("");
    setIssuedDeviceCreds(null);
    try {
      const res = await api.post("/agent/devices/register", {
        name: newDeviceName,
        selected_printer: newDevicePrinter || null,
      });
      setIssuedDeviceCreds(res.data);
      setNewDeviceName("");
      setNewDevicePrinter("");
      setNotice(`Print Agent ${res.data.device_code} registered.`);
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Device registration failed."));
    }
  }

  async function handleToggleDevice(device) {
    setError("");
    setNotice("");
    try {
      const res = await api.patch(`/owner/devices/${device.id}/toggle`);
      setNotice(`Agent ${res.data.device_code} ${res.data.is_active ? "enabled" : "disabled"}.`);
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to update Print Agent state."));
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

  async function handleToggleStaff(member) {
    setError("");
    setNotice("");
    try {
      const res = await api.patch(`/owner/staff/${member.staff_id}/toggle`);
      setNotice(`Staff member ${res.data.full_name} ${res.data.is_active ? "enabled" : "disabled"}.`);
      await loadAll();
    } catch (err) {
      setError(getApiError(err, "Failed to update staff status."));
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

  async function handleCopyYaml() {
    try {
      await navigator.clipboard.writeText(generatedYaml);
      setCopiedYaml(true);
      setTimeout(() => setCopiedYaml(false), 1800);
    } catch {
      setError("Clipboard copy failed. Use the Download config.yaml button instead.");
    }
  }

  const tabs = [
    ["overview", "Overview"],
    ["orders", `Orders (${orders.length})`],
    ["queue", `Print Queue (${jobs.length})`],
    ["printers", `Printers & Agents (${devices.length})`],
    ...(isOwner ? [["pricing", "Pricing"], ["settings", "Settings, QR & Staff"]] : []),
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold text-[#14171d]">{shop?.name || "Shop Dashboard"}</h1>
            {shop?.shop_code && (
              <span className="rounded-md border border-[#bdd3e8] bg-[#eaf1f8] px-2 py-0.5 font-mono text-xs font-semibold text-[#0f4c81]">
                {shop.shop_code}
              </span>
            )}
          </div>
          <p className="mt-0.5 font-mono text-xs text-[#6b7280]">Role: {user?.role}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {shop?.shop_code && (
            <a
              href={`/shop/${shop.shop_code}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-xs font-semibold text-[#14171d] transition hover:bg-[#f6f4ee]"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Customer Counter
            </a>
          )}
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-[#0f4c81] px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-[#0a3861]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Data
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="mt-5 flex flex-wrap gap-1.5 border-b border-[#dfdbd0] pb-3" role="tablist">
        {tabs.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`min-h-[38px] rounded-lg px-3.5 py-1.5 text-sm font-semibold transition ${
              tab === key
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

      {/* Overview */}
      {!loading && tab === "overview" && metrics && (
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
            <div key={label} className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">{label}</p>
              <p className="mt-2 font-mono text-2xl font-bold tabular-nums text-[#14171d]">{value}</p>
            </div>
          ))}
        </div>
      )}

      {/* Orders */}
      {!loading && tab === "orders" && (
        <div className="mt-6 space-y-4">
          <div className="relative max-w-sm">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#6b7280]" />
            <input
              type="search"
              value={orderSearch}
              onChange={(e) => setOrderSearch(e.target.value)}
              placeholder="Search order code, job code, or PDF..."
              className="min-h-[42px] w-full rounded-lg border border-[#c8c2b4] bg-white pl-9 pr-3 text-sm focus:border-[#0f4c81] focus:outline-none"
            />
          </div>

          <div className="overflow-x-auto rounded-xl border border-[#dfdbd0] bg-white shadow-xs">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#dfdbd0] bg-[#ede9df]/60 text-[11px] font-semibold uppercase tracking-wider text-[#4b5262]">
                <tr>
                  <th className="px-4 py-3">Order</th>
                  <th className="px-4 py-3">PDF &amp; Options</th>
                  <th className="px-4 py-3">Amount</th>
                  <th className="px-4 py-3">Payment (Mode)</th>
                  <th className="px-4 py-3">Print Job</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ede9df]">
                {filteredOrders.map((o) => (
                  <tr key={o.order_id} className="hover:bg-[#f6f4ee]/60">
                    <td className="px-4 py-3">
                      <div className="font-mono font-semibold text-[#14171d]">{o.order_code}</div>
                      <div className="text-xs text-[#6b7280]">{new Date(o.created_at).toLocaleString()}</div>
                    </td>
                    <td className="px-4 py-3">
                      {o.items?.[0] && (
                        <div>
                          <div className="font-medium text-[#14171d]">{o.items[0].original_filename}</div>
                          <div className="text-xs text-[#4b5262]">
                            {o.items[0].selected_page_count} pgs ({o.items[0].page_range_spec}) · {o.items[0].copies}x ·{" "}
                            {o.items[0].color_mode} · {o.items[0].duplex_mode} · {o.items[0].paper_size}
                          </div>
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold tabular-nums">
                      {o.currency} {o.amount}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={o.payment_status} />
                      <div className="mt-1 font-mono text-xs text-[#6b7280]">{o.transaction_id || o.payment_mode}</div>
                    </td>
                    <td className="px-4 py-3">
                      {o.job_code ? (
                        <div>
                          <StatusBadge status={o.job_status} />
                          <div className="mt-1 font-mono text-xs text-[#6b7280]">{o.job_code}</div>
                        </div>
                      ) : (
                        <span className="text-xs text-[#9ca3af]">Not queued</span>
                      )}
                    </td>
                  </tr>
                ))}
                {filteredOrders.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center text-[#6b7280]">
                      {orders.length === 0
                        ? "No customer orders yet. Share your shop QR code to receive the first PDF."
                        : "No orders match your search query."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Print Job Queue */}
      {!loading && tab === "queue" && (
        <div className="mt-6 space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[220px] max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#6b7280]" />
              <input
                type="search"
                value={jobSearch}
                onChange={(e) => setJobSearch(e.target.value)}
                placeholder="Search job code or PDF..."
                className="min-h-[42px] w-full rounded-lg border border-[#c8c2b4] bg-white pl-9 pr-3 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
            </div>
            <select
              value={jobFilter}
              onChange={(e) => setJobFilter(e.target.value)}
              aria-label="Filter jobs by status"
              className="min-h-[42px] rounded-lg border border-[#c8c2b4] bg-white px-3 text-sm font-medium text-[#14171d] focus:border-[#0f4c81] focus:outline-none"
            >
              <option value="ALL">All Statuses</option>
              <option value="QUEUED">Queued</option>
              <option value="PROCESSING">Processing</option>
              <option value="SUBMITTED_TO_SPOOLER">Submitted to Spooler</option>
              <option value="COMPLETED">Completed</option>
              <option value="NEEDS_MANUAL_CHECK">Needs Manual Check</option>
              <option value="FAILED">Failed</option>
              <option value="CANCELLED">Cancelled</option>
            </select>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2 space-y-3">
              {filteredJobs.map((j) => (
                <div
                  key={j.id}
                  onClick={() => setSelectedJob(j)}
                  className={`cursor-pointer rounded-xl border p-4 bg-white shadow-xs transition ${
                    selectedJob?.id === j.id
                      ? "border-[#0f4c81] ring-2 ring-[#0f4c81]/20"
                      : "border-[#dfdbd0] hover:border-[#c8c2b4]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-mono font-bold text-[#14171d]">{j.job_code}</span>
                      <span className="ml-2 font-mono text-xs text-[#6b7280]">Retries: {j.retry_count}</span>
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
                          className="min-h-[32px] rounded-lg bg-[#15803d] px-2.5 py-1 text-xs font-semibold text-white hover:bg-[#166534]"
                        >
                          Mark Completed
                        </button>
                      )}
                      <StatusBadge status={j.status} />
                    </div>
                  </div>
                  {j.items?.[0] && (
                    <p className="mt-2 text-sm text-[#4b5262]">
                      {j.items[0].original_filename} · {j.items[0].selected_page_count} pages × {j.items[0].copies} copies (
                      {j.items[0].color_mode}, {j.items[0].duplex_mode}, {j.items[0].paper_size})
                    </p>
                  )}
                </div>
              ))}
              {filteredJobs.length === 0 && (
                <div className="rounded-xl border border-[#dfdbd0] bg-white p-8 text-center text-sm text-[#6b7280]">
                  {jobs.length === 0 ? "Print queue is empty." : "No print jobs match the selected filter."}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs h-fit">
              <h2 className="font-bold text-[#14171d]">Job Details &amp; Actions</h2>
              {!selectedJob ? (
                <p className="mt-2 text-sm text-[#6b7280]">Select a print job to inspect logs and update status.</p>
              ) : (
                <div className="mt-4 space-y-4 text-sm">
                  <div>
                    <div className="font-mono font-bold text-[#14171d]">{selectedJob.job_code}</div>
                    <div className="mt-1.5">
                      <StatusBadge status={selectedJob.status} />
                    </div>
                    {selectedJob.failure_reason && (
                      <p className="mt-2 rounded-lg border border-[#fecaca] bg-[#fee2e2] p-2.5 text-xs text-[#991b1b]">
                        {selectedJob.failure_reason}
                      </p>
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
                        className="min-h-[36px] rounded-lg bg-[#15803d] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#166534]"
                      >
                        Mark Completed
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
                        className="min-h-[36px] rounded-lg bg-[#0f4c81] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0a3861]"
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
                        className="min-h-[36px] rounded-lg border border-[#fecaca] px-3 py-1.5 text-xs font-semibold text-[#991b1b] hover:bg-[#fee2e2]"
                      >
                        Cancel Job
                      </button>
                    )}
                  </div>

                  <div>
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">
                      Status History
                    </h3>
                    <div className="mt-2 space-y-2 max-h-64 overflow-y-auto">
                      {selectedJob.logs.map((l) => (
                        <div key={l.id} className="rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-2.5 text-xs">
                          <div className="flex justify-between font-semibold text-[#14171d]">
                            <span className="font-mono">{l.new_status}</span>
                            <span className="font-mono text-[#6b7280]">{l.actor_type}</span>
                          </div>
                          <p className="mt-0.5 text-[#4b5262]">{l.message}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Printers & Agents */}
      {!loading && tab === "printers" && (
        <div className="mt-6 space-y-6">
          {isOwner && (
            <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
              <h2 className="font-bold text-[#14171d]">Register Print Agent (Shop Windows PC)</h2>
              <form onSubmit={handleRegisterDevice} className="mt-3 flex flex-col gap-3 sm:flex-row">
                <input
                  type="text"
                  required
                  placeholder="Computer Name (e.g. Counter PC 1)"
                  value={newDeviceName}
                  onChange={(e) => setNewDeviceName(e.target.value)}
                  className="min-h-[44px] flex-1 rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
                />
                <input
                  type="text"
                  placeholder="Preferred Printer (optional)"
                  value={newDevicePrinter}
                  onChange={(e) => setNewDevicePrinter(e.target.value)}
                  className="min-h-[44px] flex-1 rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
                />
                <button
                  type="submit"
                  className="inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-lg bg-[#0f4c81] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0a3861]"
                >
                  <Plus className="h-4 w-4" />
                  Register Agent
                </button>
              </form>

              {issuedDeviceCreds && (
                <div className="mt-4 rounded-xl border border-[#fde68a] bg-[#fef3c7] p-4 text-xs space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-bold text-[#78350f]">
                      Save as <code className="font-mono">print-agent/config.yaml</code> now — the token is displayed once.
                    </p>
                    <label className="inline-flex items-center gap-1.5 font-medium text-[#78350f] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={agentTestModeYaml}
                        onChange={(e) => setAgentTestModeYaml(e.target.checked)}
                        className="h-4 w-4 accent-[#0f4c81]"
                      />
                      Simulated test_mode (no physical paper)
                    </label>
                  </div>
                  <pre className="overflow-x-auto rounded-lg bg-[#14171d] p-3.5 font-mono text-xs text-[#f6f4ee]">
                    {generatedYaml}
                  </pre>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        const blob = new Blob([generatedYaml], { type: "text/yaml" });
                        const url = URL.createObjectURL(blob);
                        const a = document.createElement("a");
                        a.href = url;
                        a.download = "config.yaml";
                        a.click();
                        URL.revokeObjectURL(url);
                      }}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg bg-[#92400e] px-3.5 py-1.5 font-semibold text-white hover:bg-[#78350f]"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download config.yaml
                    </button>
                    <button
                      type="button"
                      onClick={handleCopyYaml}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-[#b45309] bg-white px-3.5 py-1.5 font-semibold text-[#78350f] hover:bg-[#fef3c7]"
                    >
                      {copiedYaml ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                      {copiedYaml ? "Copied" : "Copy YAML"}
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            {devices.map((d) => (
              <div key={d.id} className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="font-bold text-[#14171d]">{d.name}</div>
                    <div className="font-mono text-xs text-[#6b7280]">{d.device_code}</div>
                  </div>
                  <StatusBadge status={d.status} />
                </div>
                <div className="mt-3 text-xs text-[#4b5262] space-y-1">
                  <p>Selected Printer: {d.selected_printer || "Default Windows Printer"}</p>
                  <p>
                    Last Seen: {d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : "Never connected"}
                  </p>
                  <div className="flex items-center justify-between pt-2">
                    <span>Account Active: {d.is_active ? "Yes" : "Disabled"}</span>
                    {isOwner && (
                      <button
                        type="button"
                        onClick={() => handleToggleDevice(d)}
                        className="min-h-[34px] rounded-lg border border-[#c8c2b4] bg-white px-3 py-1 font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
                      >
                        {d.is_active ? "Disable" : "Enable"}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
            {devices.length === 0 && (
              <div className="md:col-span-2 rounded-xl border border-[#dfdbd0] bg-white p-8 text-center text-sm text-[#6b7280]">
                No Print Agent registered yet. Register a Windows PC above to generate <code className="font-mono">config.yaml</code>.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Pricing */}
      {!loading && tab === "pricing" && pricing && isOwner && (
        <form
          onSubmit={handleSavePricing}
          className="mt-6 max-w-2xl rounded-xl border border-[#dfdbd0] bg-white p-6 shadow-xs space-y-4"
        >
          <h2 className="text-lg font-bold text-[#14171d]">Configure Shop Pricing ({pricing.currency})</h2>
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
                <label className="block text-xs font-semibold text-[#4b5262]">{label}</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={pricing[field]}
                  onChange={(e) => setPricing({ ...pricing, [field]: e.target.value })}
                  className="mt-1 min-h-[42px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3 py-2 font-mono text-sm tabular-nums focus:border-[#0f4c81] focus:outline-none"
                />
              </div>
            ))}
          </div>
          <button
            type="submit"
            className="min-h-[44px] rounded-lg bg-[#0f4c81] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#0a3861]"
          >
            Save Pricing
          </button>
        </form>
      )}

      {/* Settings, QR & Staff */}
      {!loading && tab === "settings" && shop && isOwner && (
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <div className="space-y-6">
            <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
              <h2 className="font-bold text-[#14171d]">Shop QR Code</h2>
              <div className="mt-4 flex flex-col items-center rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-4">
                <img src={shop.qr_download_url} alt="Shop QR" className="h-40 w-40 rounded-lg bg-white p-2" />
                <p className="mt-2 font-mono text-xs text-[#4b5262] break-all">{shop.qr_target_url}</p>
                <a
                  href={shop.qr_download_url}
                  download={`${shop.shop_code}_qr.png`}
                  className="mt-3 inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#14171d] hover:bg-[#ede9df]/60"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download QR PNG
                </a>
              </div>
            </div>

            <form onSubmit={handleSaveShop} className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs space-y-3">
              <h2 className="font-bold text-[#14171d]">Shop Profile &amp; Capabilities</h2>
              <input
                type="text"
                required
                minLength={2}
                value={shop.name}
                onChange={(e) => setShop({ ...shop, name: e.target.value })}
                className="min-h-[42px] w-full rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
              <input
                type="text"
                required
                minLength={8}
                value={shop.mobile}
                onChange={(e) => setShop({ ...shop, mobile: e.target.value })}
                className="min-h-[42px] w-full rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
              <textarea
                rows={2}
                required
                minLength={5}
                value={shop.address}
                onChange={(e) => setShop({ ...shop, address: e.target.value })}
                className="w-full rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
              <div className="flex flex-wrap gap-4 text-sm">
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={shop.supports_color}
                    onChange={(e) => setShop({ ...shop, supports_color: e.target.checked })}
                    className="h-4 w-4 accent-[#0f4c81]"
                  />
                  Color
                </label>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={shop.supports_duplex}
                    onChange={(e) => setShop({ ...shop, supports_duplex: e.target.checked })}
                    className="h-4 w-4 accent-[#0f4c81]"
                  />
                  Duplex
                </label>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={shop.supports_a3}
                    onChange={(e) => setShop({ ...shop, supports_a3: e.target.checked })}
                    className="h-4 w-4 accent-[#0f4c81]"
                  />
                  A3
                </label>
              </div>
              <button
                type="submit"
                className="min-h-[42px] rounded-lg bg-[#0f4c81] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0a3861]"
              >
                Save Settings
              </button>
            </form>
          </div>

          <div className="space-y-6">
            <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs space-y-4">
              <h2 className="font-bold text-[#14171d]">Staff Management</h2>
              <form onSubmit={handleAddStaff} className="grid gap-2.5 sm:grid-cols-2">
                <input
                  type="text"
                  required
                  minLength={2}
                  placeholder="Staff Full Name"
                  value={staffForm.full_name}
                  onChange={(e) => setStaffForm({ ...staffForm, full_name: e.target.value })}
                  className="min-h-[42px] rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
                />
                <input
                  type="tel"
                  required
                  minLength={8}
                  placeholder="Mobile"
                  value={staffForm.mobile}
                  onChange={(e) => setStaffForm({ ...staffForm, mobile: e.target.value })}
                  className="min-h-[42px] rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
                />
                <input
                  type="email"
                  required
                  placeholder="Staff Email"
                  value={staffForm.email}
                  onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })}
                  className="min-h-[42px] rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
                />
                <input
                  type="password"
                  required
                  minLength={8}
                  maxLength={72}
                  placeholder="Password (min 8)"
                  value={staffForm.password}
                  onChange={(e) => setStaffForm({ ...staffForm, password: e.target.value })}
                  className="min-h-[42px] rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
                />
                <button
                  type="submit"
                  className="sm:col-span-2 min-h-[42px] rounded-lg bg-[#0f4c81] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0a3861]"
                >
                  Add Staff Member
                </button>
              </form>

              <div className="space-y-2">
                {staff.map((s) => (
                  <div
                    key={s.staff_id}
                    className="flex items-center justify-between rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-3 text-sm"
                  >
                    <div>
                      <div className="font-medium text-[#14171d]">{s.full_name}</div>
                      <div className="text-xs text-[#6b7280]">{s.email}</div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleToggleStaff(s)}
                      className={`min-h-[34px] rounded-lg px-3 py-1 text-xs font-semibold ${
                        s.is_active
                          ? "border border-[#bbf7d0] bg-[#dcfce7] text-[#166534]"
                          : "border border-[#dfdbd0] bg-white text-[#4b5262]"
                      }`}
                    >
                      {s.is_active ? "Active (Disable)" : "Disabled (Enable)"}
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <form
              onSubmit={handleChangePassword}
              className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs space-y-3"
            >
              <h2 className="font-bold text-[#14171d]">Change Password</h2>
              <input
                type="password"
                required
                placeholder="Current Password"
                value={pwForm.current_password}
                onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
                className="min-h-[42px] w-full rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
              <input
                type="password"
                required
                minLength={8}
                maxLength={72}
                placeholder="New Password (min 8 chars)"
                value={pwForm.new_password}
                onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
                className="min-h-[42px] w-full rounded-lg border border-[#c8c2b4] px-3 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
              <button
                type="submit"
                className="min-h-[42px] rounded-lg border border-[#c8c2b4] bg-white px-4 py-2 text-sm font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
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
