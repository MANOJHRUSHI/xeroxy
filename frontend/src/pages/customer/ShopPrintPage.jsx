import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  CheckCircle2,
  FileText,
  FileUp,
  Info,
  Loader2,
  Minus,
  Plus,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { api, getApiError } from "../../services/api";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { StatusBadge } from "../../components/StatusBadge";

const TERMINAL_JOB_STATUSES = new Set(["COMPLETED", "FAILED", "CANCELLED", "NEEDS_MANUAL_CHECK"]);

export function ShopPrintPage() {
  const { shopCode } = useParams();
  const normalizedCode = (shopCode || "").toUpperCase();

  const [shop, setShop] = useState(null);
  const [shopLoading, setShopLoading] = useState(true);
  const [shopError, setShopError] = useState("");

  // Upload & Options state
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [uploadInfo, setUploadInfo] = useState(null);
  const [pageMode, setPageMode] = useState("ALL");
  const [customRange, setCustomRange] = useState("1-1");
  const [colorMode, setColorMode] = useState("BW");
  const [duplexMode, setDuplexMode] = useState("SINGLE");
  const [paperSize, setPaperSize] = useState("A4");
  const [copiesInput, setCopiesInput] = useState("1");

  const [quote, setQuote] = useState(null);
  const [quoting, setQuoting] = useState(false);
  const [formError, setFormError] = useState("");

  // Order & Demo Payment state
  const [order, setOrder] = useState(null);
  const [creatingOrder, setCreatingOrder] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState("DEMO_GATEWAY");
  const [paymentStage, setPaymentStage] = useState("IDLE"); // IDLE | PROCESSING | SUCCESS | FAILED | CANCELLED
  const [paymentResult, setPaymentResult] = useState(null);
  const [liveStatus, setLiveStatus] = useState(null);
  const [confirmCancelOpen, setConfirmCancelOpen] = useState(false);

  const parsedCopies = Math.max(1, Math.min(100, Number.parseInt(copiesInput, 10) || 1));
  const effectiveRangeSpec = pageMode === "ALL" ? "ALL" : customRange;
  const currentJobStatus = liveStatus?.job_status || paymentResult?.job_status;

  useEffect(() => {
    setShopLoading(true);
    setShopError("");
    setUploadInfo(null);
    setQuote(null);
    setOrder(null);
    setPaymentStage("IDLE");
    setPaymentResult(null);
    setLiveStatus(null);
    api
      .get(`/shops/public/${normalizedCode}`)
      .then((res) => {
        setShop(res.data);
        setColorMode("BW");
        setDuplexMode("SINGLE");
        setPaperSize("A4");
      })
      .catch((err) => setShopError(getApiError(err, "Shop not found.")))
      .finally(() => setShopLoading(false));
  }, [normalizedCode]);

  useEffect(() => {
    if (!uploadInfo || !shop) return;
    const timer = setTimeout(() => {
      calculateQuote();
    }, 220);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uploadInfo, pageMode, customRange, colorMode, duplexMode, paperSize, parsedCopies]);

  // Auto-poll live print status after successful demo payment while job is active
  useEffect(() => {
    if (paymentStage !== "SUCCESS" || !order?.order_code || !order?.order_access_token) return;
    if (currentJobStatus && TERMINAL_JOB_STATUSES.has(currentJobStatus)) return;

    const timer = setInterval(() => {
      refreshOrderStatus(order.order_code, order.order_access_token, { silent: true });
    }, 3500);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paymentStage, order?.order_code, order?.order_access_token, currentJobStatus]);

  async function processSelectedFile(file) {
    if (!file || !shop?.is_active) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setFormError("Only PDF files (.pdf) are accepted.");
      return;
    }
    if (file.size === 0) {
      setFormError("The selected PDF file is empty.");
      return;
    }
    if (file.size > 25 * 1024 * 1024) {
      setFormError("PDF exceeds the 25 MB upload limit.");
      return;
    }

    setFormError("");
    setQuote(null);
    setOrder(null);
    setPaymentStage("IDLE");
    setPaymentResult(null);
    setLiveStatus(null);
    setUploading(true);

    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api.post(`/customer/shops/${normalizedCode}/upload-pdf`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setUploadInfo(res.data);
      setPageMode("ALL");
      setCustomRange(`1-${res.data.total_pdf_pages}`);
    } catch (err) {
      setFormError(getApiError(err, "Failed to upload PDF."));
      setUploadInfo(null);
    } finally {
      setUploading(false);
    }
  }

  function handleFileChange(e) {
    const file = e.target.files?.[0];
    if (file) processSelectedFile(file);
    e.target.value = "";
  }

  function handleDrop(e) {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) processSelectedFile(file);
  }

  async function calculateQuote() {
    if (!uploadInfo) return;
    setQuoting(true);
    setFormError("");
    try {
      const res = await api.post(`/customer/shops/${normalizedCode}/calculate-price`, {
        upload_id: uploadInfo.upload_id,
        upload_token: uploadInfo.upload_token,
        page_range_spec: effectiveRangeSpec,
        color_mode: colorMode,
        duplex_mode: duplexMode,
        paper_size: paperSize,
        copies: parsedCopies,
      });
      setQuote(res.data);
    } catch (err) {
      setQuote(null);
      setFormError(getApiError(err, "Invalid printing options."));
    } finally {
      setQuoting(false);
    }
  }

  async function handleProceedToPayment() {
    if (!uploadInfo || !quote) return;
    setCreatingOrder(true);
    setFormError("");
    try {
      const res = await api.post(`/customer/shops/${normalizedCode}/orders`, {
        upload_id: uploadInfo.upload_id,
        upload_token: uploadInfo.upload_token,
        page_range_spec: effectiveRangeSpec,
        color_mode: colorMode,
        duplex_mode: duplexMode,
        paper_size: paperSize,
        copies: parsedCopies,
      });
      setOrder(res.data);
      setPaymentStage("IDLE");
    } catch (err) {
      setFormError(getApiError(err, "Could not create order."));
    } finally {
      setCreatingOrder(false);
    }
  }

  async function handleDemoPay(outcome = "SUCCESS") {
    if (!order) return;
    setPaymentStage("PROCESSING");
    setFormError("");
    try {
      await new Promise((resolve) => setTimeout(resolve, 900));
      const res = await api.post("/payments/demo/pay", {
        order_code: order.order_code,
        order_access_token: order.order_access_token,
        expected_amount: order.amount,
        payment_method: paymentMethod,
        simulate_outcome: outcome,
      });
      setPaymentResult(res.data);
      if (outcome === "FAILED" || res.data.payment_status === "FAILED") {
        setPaymentStage("FAILED");
      } else {
        setPaymentStage("SUCCESS");
        await refreshOrderStatus(order.order_code, order.order_access_token);
      }
    } catch (err) {
      setPaymentStage("FAILED");
      setFormError(getApiError(err, "Demo payment failed."));
    }
  }

  async function handleCancelOrder() {
    setConfirmCancelOpen(false);
    if (!order) return;
    setFormError("");
    try {
      const res = await api.post("/payments/demo/cancel", {
        order_code: order.order_code,
        order_access_token: order.order_access_token,
        reason: "Cancelled by customer before payment",
      });
      setPaymentResult(res.data);
      setPaymentStage("CANCELLED");
    } catch (err) {
      setFormError(getApiError(err, "Could not cancel order."));
    }
  }

  async function refreshOrderStatus(
    code = order?.order_code,
    token = order?.order_access_token,
    { silent = false } = {}
  ) {
    if (!code || !token) return;
    try {
      const res = await api.get(`/customer/orders/${code}`, {
        headers: { "X-Order-Token": token },
      });
      setLiveStatus(res.data);
    } catch (err) {
      if (!silent) {
        setFormError(getApiError(err, "Could not refresh order status."));
      }
    }
  }

  function resetAllForNewPrint() {
    setOrder(null);
    setUploadInfo(null);
    setQuote(null);
    setPaymentResult(null);
    setLiveStatus(null);
    setPaymentStage("IDLE");
    setFormError("");
  }

  if (shopLoading) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-10 space-y-4">
        <div className="h-28 animate-pulse rounded-xl border border-[#dfdbd0] bg-white" />
        <div className="h-64 animate-pulse rounded-xl border border-[#dfdbd0] bg-white" />
      </div>
    );
  }

  if (shopError || !shop) {
    return (
      <div className="mx-auto max-w-md px-4 py-12">
        <div className="rounded-xl border border-[#fecaca] bg-white p-7 text-center shadow-xs">
          <XCircle className="mx-auto h-10 w-10 text-[#b91c1c]" />
          <h1 className="mt-3 text-lg font-bold text-[#14171d]">Shop Unavailable</h1>
          <p className="mt-1.5 text-sm text-[#4b5262]">{shopError || "No shop matches this QR code."}</p>
          <Link
            to="/"
            className="mt-5 inline-flex min-h-[44px] items-center rounded-lg bg-[#0f4c81] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0a3861]"
          >
            Enter Another Shop Code
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-6 sm:px-6 sm:py-10">
      {/* Shop Header */}
      <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="font-mono text-xs font-semibold text-[#0f4c81]">{shop.shop_code}</div>
            <h1 className="mt-0.5 text-xl font-bold text-[#14171d] sm:text-2xl">{shop.name}</h1>
            <p className="mt-0.5 text-xs text-[#4b5262]">{shop.address}</p>
          </div>
          <StatusBadge status={shop.is_active ? "ACTIVE" : "SUSPENDED"} />
        </div>
        <div className="mt-4 flex flex-wrap gap-2 text-xs text-[#4b5262]">
          <span className="rounded-md border border-[#dfdbd0] bg-[#f6f4ee] px-2.5 py-1 font-mono tabular-nums">
            B&amp;W: {shop.pricing.currency} {shop.pricing.bw_per_page}/pg
          </span>
          {shop.supports_color && (
            <span className="rounded-md border border-[#dfdbd0] bg-[#f6f4ee] px-2.5 py-1 font-mono tabular-nums">
              Color: {shop.pricing.currency} {shop.pricing.color_per_page}/pg
            </span>
          )}
          <span className="rounded-md border border-[#dfdbd0] bg-[#f6f4ee] px-2.5 py-1">
            {shop.supports_duplex ? "Single & Double-Sided" : "Single-Sided Only"}
          </span>
          <span className="rounded-md border border-[#dfdbd0] bg-[#f6f4ee] px-2.5 py-1">
            {shop.supports_a3 ? "A4 & A3" : "A4 Only"}
          </span>
        </div>
      </div>

      {!shop.is_active && (
        <div
          role="alert"
          className="mt-4 rounded-xl border border-[#fecaca] bg-[#fee2e2] p-4 text-sm font-medium text-[#991b1b]"
        >
          This shop is currently deactivated and not accepting print orders.
        </div>
      )}

      {formError && (
        <div
          role="alert"
          className="mt-4 rounded-xl border border-[#fecaca] bg-[#fee2e2] px-4 py-3 text-sm font-medium text-[#991b1b]"
        >
          {formError}
        </div>
      )}

      {/* Order & Demo Payment Flow */}
      {order ? (
        <div className="sp-enter mt-5 rounded-xl border border-[#dfdbd0] bg-white p-6 shadow-xs">
          <div className="flex items-start gap-2.5 rounded-lg border border-[#fde68a] bg-[#fef3c7] p-3.5 text-xs text-[#78350f]">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#92400e]" />
            <div>
              <strong>Demo Payment Mode:</strong> Simulated payment for prototype verification. No real money is collected and no bank/UPI credentials are requested.
            </div>
          </div>

          {paymentStage === "PROCESSING" && (
            <div className="py-12 text-center">
              <Loader2 className="mx-auto h-9 w-9 animate-spin text-[#0f4c81]" />
              <h2 className="mt-4 text-lg font-bold text-[#14171d]">Processing Demo Payment</h2>
              <p className="mt-1 font-mono text-xs text-[#4b5262]">Verifying {order.order_code} with backend</p>
            </div>
          )}

          {paymentStage === "SUCCESS" && paymentResult && (
            <div className="mt-5 space-y-5">
              <div className="rounded-xl border border-[#bbf7d0] bg-[#dcfce7]/55 p-5 text-center">
                <CheckCircle2 className="mx-auto h-10 w-10 text-[#15803d]" />
                <h2 className="mt-2 text-xl font-bold text-[#14532d]">Demo Payment Verified</h2>
                <p className="mt-1 text-sm text-[#166534]">{paymentResult.message}</p>
              </div>

              <div className="rounded-xl border border-[#dfdbd0] bg-[#f6f4ee] p-4 text-sm space-y-2.5">
                <div className="flex justify-between">
                  <span className="text-[#4b5262]">Order Code</span>
                  <span className="font-mono font-semibold text-[#14171d]">{order.order_code}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#4b5262]">Demo Transaction ID</span>
                  <span className="font-mono text-[#14171d]">{paymentResult.transaction_id}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#4b5262]">Print Job ID</span>
                  <span className="font-mono font-bold text-[#0f4c81]">
                    {liveStatus?.job_code || paymentResult.job_code}
                  </span>
                </div>
                <div className="flex items-center justify-between border-t border-[#dfdbd0] pt-2.5">
                  <span className="text-[#4b5262]">Live Queue Status</span>
                  <StatusBadge status={currentJobStatus} />
                </div>
              </div>

              {currentJobStatus && !TERMINAL_JOB_STATUSES.has(currentJobStatus) && (
                <p className="text-center font-mono text-xs text-[#6b7280]">
                  Auto-refreshing status from counter Print Agent...
                </p>
              )}

              <div className="flex flex-col gap-3 sm:flex-row">
                <button
                  type="button"
                  onClick={() => refreshOrderStatus()}
                  className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-lg border border-[#c8c2b4] bg-white px-4 py-2.5 text-sm font-semibold text-[#14171d] transition hover:bg-[#f6f4ee]"
                >
                  <RefreshCw className="h-4 w-4" />
                  Refresh Print Status
                </button>
                <button
                  type="button"
                  onClick={resetAllForNewPrint}
                  className="min-h-[44px] flex-1 rounded-lg bg-[#0f4c81] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#0a3861]"
                >
                  Print Another PDF
                </button>
              </div>
            </div>
          )}

          {paymentStage === "FAILED" && (
            <div className="mt-5 space-y-4 text-center">
              <XCircle className="mx-auto h-10 w-10 text-[#b91c1c]" />
              <h2 className="text-lg font-bold text-[#14171d]">Demo Payment Failed</h2>
              <p className="text-sm text-[#4b5262]">
                {paymentResult?.message || "Payment did not complete. No print job was queued."}
              </p>
              <button
                type="button"
                onClick={resetAllForNewPrint}
                className="min-h-[44px] rounded-lg bg-[#0f4c81] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#0a3861]"
              >
                Start New Order
              </button>
            </div>
          )}

          {paymentStage === "CANCELLED" && (
            <div className="mt-5 space-y-4 text-center">
              <XCircle className="mx-auto h-10 w-10 text-[#4b5262]" />
              <h2 className="text-lg font-bold text-[#14171d]">Order Cancelled</h2>
              <p className="text-sm text-[#4b5262]">
                Order <span className="font-mono font-semibold">{order.order_code}</span> was cancelled. No print job was created.
              </p>
              <button
                type="button"
                onClick={() => {
                  setOrder(null);
                  setPaymentStage("IDLE");
                }}
                className="min-h-[44px] rounded-lg bg-[#0f4c81] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#0a3861]"
              >
                Back to Print Settings
              </button>
            </div>
          )}

          {paymentStage === "IDLE" && (
            <div className="mt-5 space-y-5">
              <div>
                <h2 className="text-lg font-bold text-[#14171d]">Order Review &amp; Demo Payment</h2>
                <p className="mt-0.5 font-mono text-xs text-[#6b7280]">Order: {order.order_code}</p>
              </div>

              <div className="rounded-xl border border-[#dfdbd0] bg-[#f6f4ee] p-4 text-sm space-y-2">
                <div className="flex justify-between gap-4">
                  <span className="text-[#4b5262]">Document</span>
                  <span className="truncate font-semibold text-[#14171d]">{uploadInfo?.original_filename}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#4b5262]">Pages × Copies</span>
                  <span className="font-mono tabular-nums">
                    {quote?.selected_page_count} pages × {parsedCopies}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#4b5262]">Print Settings</span>
                  <span className="font-mono text-xs uppercase">
                    {colorMode} · {duplexMode} · {paperSize}
                  </span>
                </div>
                <div className="flex justify-between border-t border-dashed border-[#c8c2b4] pt-2.5 text-base font-bold text-[#14171d]">
                  <span>Total Amount (DEMO)</span>
                  <span className="font-mono tabular-nums text-[#0f4c81]">
                    {order.currency} {order.amount}
                  </span>
                </div>
              </div>

              <div>
                <span className="block text-xs font-semibold uppercase tracking-wider text-[#4b5262]">
                  Demo Payment Channel
                </span>
                <div className="mt-2 grid grid-cols-3 gap-2">
                  {[
                    ["DEMO_GATEWAY", "Demo Gateway"],
                    ["DEMO_UPI", "Demo UPI"],
                    ["DEMO_CARD", "Demo Card"],
                  ].map(([code, label]) => (
                    <button
                      key={code}
                      type="button"
                      onClick={() => setPaymentMethod(code)}
                      className={`min-h-[42px] rounded-lg border px-2 py-2 text-xs font-semibold transition ${
                        paymentMethod === code
                          ? "border-[#0f4c81] bg-[#eaf1f8] text-[#0f4c81]"
                          : "border-[#dfdbd0] bg-white text-[#4b5262] hover:bg-[#f6f4ee]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex flex-col gap-2.5 sm:flex-row">
                <button
                  type="button"
                  onClick={() => handleDemoPay("SUCCESS")}
                  className="min-h-[46px] flex-1 rounded-lg bg-[#15803d] px-5 py-2.5 text-sm font-bold text-white transition hover:bg-[#166534]"
                >
                  Pay Now (Demo Success)
                </button>
                <button
                  type="button"
                  onClick={() => handleDemoPay("FAILED")}
                  className="min-h-[46px] rounded-lg border border-[#c8c2b4] bg-white px-4 py-2.5 text-xs font-semibold text-[#4b5262] transition hover:bg-[#f6f4ee]"
                >
                  Simulate Failure
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmCancelOpen(true)}
                  className="min-h-[46px] rounded-lg border border-[#fecaca] bg-[#fee2e2]/40 px-4 py-2.5 text-sm font-semibold text-[#991b1b] transition hover:bg-[#fee2e2]"
                >
                  Cancel Order
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Upload & Print Configuration Flow */
        <div className="mt-5 grid gap-5 lg:grid-cols-12">
          <div className="lg:col-span-7 space-y-5">
            {/* Step 1: Upload */}
            <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs">
              <h2 className="text-base font-bold text-[#14171d]">Upload PDF Document</h2>
              <label
                onDragOver={(e) => {
                  e.preventDefault();
                  if (shop.is_active && !uploading) setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={handleDrop}
                className={`mt-3 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition ${
                  dragActive
                    ? "border-[#0f4c81] bg-[#eaf1f8]"
                    : "border-[#c8c2b4] bg-[#f6f4ee] hover:border-[#0f4c81] hover:bg-[#eaf1f8]/50"
                }`}
              >
                <FileUp className="h-7 w-7 text-[#0f4c81]" />
                <span className="mt-2 text-sm font-semibold text-[#14171d]">
                  {uploading ? "Uploading and counting pages..." : "Drop a PDF here or tap to browse"}
                </span>
                <span className="mt-1 text-xs text-[#6b7280]">Unencrypted PDF files up to 25 MB</span>
                <input
                  type="file"
                  accept="application/pdf,.pdf"
                  disabled={!shop.is_active || uploading}
                  onChange={handleFileChange}
                  className="hidden"
                />
              </label>

              {uploadInfo && (
                <div className="mt-3 flex items-center justify-between gap-2 rounded-lg border border-[#bbf7d0] bg-[#dcfce7]/55 px-3.5 py-2.5 text-sm">
                  <div className="flex items-center gap-2 min-w-0">
                    <FileText className="h-4 w-4 shrink-0 text-[#15803d]" />
                    <span className="truncate font-semibold text-[#14532d]">{uploadInfo.original_filename}</span>
                  </div>
                  <span className="shrink-0 font-mono text-xs font-semibold text-[#166534] tabular-nums">
                    {uploadInfo.total_pdf_pages} pages
                  </span>
                </div>
              )}
            </div>

            {/* Step 2: Print Options */}
            {uploadInfo && (
              <div className="sp-enter rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs space-y-4">
                <h2 className="text-base font-bold text-[#14171d]">Print Options</h2>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <span className="block text-xs font-semibold uppercase tracking-wider text-[#4b5262]">
                      Color Mode
                    </span>
                    <div className="mt-1.5 grid grid-cols-2 gap-1.5 rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-1">
                      <button
                        type="button"
                        onClick={() => setColorMode("BW")}
                        className={`min-h-[40px] rounded-md text-xs font-semibold transition ${
                          colorMode === "BW" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                        }`}
                      >
                        Black &amp; White
                      </button>
                      <button
                        type="button"
                        disabled={!shop.supports_color}
                        onClick={() => setColorMode("COLOR")}
                        className={`min-h-[40px] rounded-md text-xs font-semibold transition disabled:opacity-40 ${
                          colorMode === "COLOR" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                        }`}
                      >
                        Color
                      </button>
                    </div>
                  </div>

                  <div>
                    <span className="block text-xs font-semibold uppercase tracking-wider text-[#4b5262]">
                      Sides
                    </span>
                    <div className="mt-1.5 grid grid-cols-2 gap-1.5 rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-1">
                      <button
                        type="button"
                        onClick={() => setDuplexMode("SINGLE")}
                        className={`min-h-[40px] rounded-md text-xs font-semibold transition ${
                          duplexMode === "SINGLE" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                        }`}
                      >
                        Single-Sided
                      </button>
                      <button
                        type="button"
                        disabled={!shop.supports_duplex}
                        onClick={() => setDuplexMode("DOUBLE")}
                        className={`min-h-[40px] rounded-md text-xs font-semibold transition disabled:opacity-40 ${
                          duplexMode === "DOUBLE" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                        }`}
                      >
                        Double-Sided
                      </button>
                    </div>
                  </div>

                  <div>
                    <span className="block text-xs font-semibold uppercase tracking-wider text-[#4b5262]">
                      Paper Size
                    </span>
                    <div className="mt-1.5 grid grid-cols-2 gap-1.5 rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-1">
                      <button
                        type="button"
                        onClick={() => setPaperSize("A4")}
                        className={`min-h-[40px] rounded-md text-xs font-semibold transition ${
                          paperSize === "A4" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                        }`}
                      >
                        A4
                      </button>
                      <button
                        type="button"
                        disabled={!shop.supports_a3}
                        onClick={() => setPaperSize("A3")}
                        className={`min-h-[40px] rounded-md text-xs font-semibold transition disabled:opacity-40 ${
                          paperSize === "A3" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                        }`}
                      >
                        A3
                      </button>
                    </div>
                  </div>

                  <div>
                    <label
                      htmlFor="copies-input"
                      className="block text-xs font-semibold uppercase tracking-wider text-[#4b5262]"
                    >
                      Copies (1–100)
                    </label>
                    <div className="mt-1.5 flex items-center gap-1.5">
                      <button
                        type="button"
                        aria-label="Decrease copies"
                        onClick={() => setCopiesInput(String(Math.max(1, parsedCopies - 1)))}
                        className="inline-flex h-[42px] w-[42px] items-center justify-center rounded-lg border border-[#c8c2b4] bg-white text-[#14171d] hover:bg-[#f6f4ee]"
                      >
                        <Minus className="h-4 w-4" />
                      </button>
                      <input
                        id="copies-input"
                        type="number"
                        min={1}
                        max={100}
                        value={copiesInput}
                        onChange={(e) => setCopiesInput(e.target.value)}
                        onBlur={() => setCopiesInput(String(parsedCopies))}
                        className="h-[42px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3 text-center font-mono text-sm font-semibold tabular-nums focus:border-[#0f4c81] focus:outline-none"
                      />
                      <button
                        type="button"
                        aria-label="Increase copies"
                        onClick={() => setCopiesInput(String(Math.min(100, parsedCopies + 1)))}
                        className="inline-flex h-[42px] w-[42px] items-center justify-center rounded-lg border border-[#c8c2b4] bg-white text-[#14171d] hover:bg-[#f6f4ee]"
                      >
                        <Plus className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </div>

                <div>
                  <span className="block text-xs font-semibold uppercase tracking-wider text-[#4b5262]">
                    Page Range
                  </span>
                  <div className="mt-2 flex flex-wrap gap-4 text-sm">
                    <label className="inline-flex min-h-[36px] items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        checked={pageMode === "ALL"}
                        onChange={() => setPageMode("ALL")}
                        className="h-4 w-4 accent-[#0f4c81]"
                      />
                      All pages (1–{uploadInfo.total_pdf_pages})
                    </label>
                    <label className="inline-flex min-h-[36px] items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        checked={pageMode === "CUSTOM"}
                        onChange={() => setPageMode("CUSTOM")}
                        className="h-4 w-4 accent-[#0f4c81]"
                      />
                      Custom pages
                    </label>
                  </div>
                  {pageMode === "CUSTOM" && (
                    <input
                      type="text"
                      value={customRange}
                      onChange={(e) => setCustomRange(e.target.value)}
                      placeholder="e.g. 1-3, 5"
                      className="mt-2 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 font-mono text-sm focus:border-[#0f4c81] focus:outline-none"
                    />
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Sticky Live Ticket & Price Breakdown */}
          <div className="lg:col-span-5">
            <div className="rounded-xl border border-[#dfdbd0] bg-white p-5 shadow-xs lg:sticky lg:top-20">
              <h2 className="text-base font-bold text-[#14171d]">Price Breakdown</h2>
              {!uploadInfo && (
                <p className="mt-2 text-sm text-[#6b7280]">
                  Upload a PDF on the left to inspect the exact server-calculated quote.
                </p>
              )}

              {uploadInfo && quoting && !quote && (
                <p className="mt-3 font-mono text-xs text-[#6b7280]">Calculating authoritative price...</p>
              )}

              {quote && (
                <div className="mt-4 space-y-2.5 text-sm">
                  <div className="flex justify-between gap-2 text-[#4b5262]">
                    <span>Selected pages ({quote.selected_pages_preview})</span>
                    <span className="shrink-0 font-mono tabular-nums">
                      {quote.selected_page_count} × {quote.copies} @ {quote.currency} {quote.effective_page_rate}
                    </span>
                  </div>
                  <div className="flex justify-between text-[#4b5262]">
                    <span>Pages subtotal</span>
                    <span className="font-mono tabular-nums">
                      {quote.currency} {quote.pages_subtotal}
                    </span>
                  </div>
                  {Number(quote.duplex_or_sided_fee) > 0 && (
                    <div className="flex justify-between text-[#4b5262]">
                      <span>Sided fee</span>
                      <span className="font-mono tabular-nums">
                        {quote.currency} {quote.duplex_or_sided_fee}
                      </span>
                    </div>
                  )}
                  {Number(quote.copy_handling_fee) > 0 && (
                    <div className="flex justify-between text-[#4b5262]">
                      <span>Copy handling fee</span>
                      <span className="font-mono tabular-nums">
                        {quote.currency} {quote.copy_handling_fee}
                      </span>
                    </div>
                  )}
                  {Number(quote.minimum_adjustment) > 0 && (
                    <div className="flex justify-between text-[#4b5262]">
                      <span>Minimum order adjustment</span>
                      <span className="font-mono tabular-nums">
                        {quote.currency} {quote.minimum_adjustment}
                      </span>
                    </div>
                  )}

                  <div className="flex items-baseline justify-between border-t border-dashed border-[#c8c2b4] pt-3">
                    <span className="font-bold text-[#14171d]">Final Total</span>
                    <span className="font-mono text-xl font-bold tabular-nums text-[#0f4c81]">
                      {quote.currency} {quote.final_amount}
                    </span>
                  </div>

                  <button
                    type="button"
                    disabled={creatingOrder || quoting}
                    onClick={handleProceedToPayment}
                    className="mt-3 min-h-[46px] w-full rounded-lg bg-[#0f4c81] px-4 py-2.5 text-sm font-bold text-white transition hover:bg-[#0a3861] disabled:opacity-60"
                  >
                    {creatingOrder ? "Creating Order..." : "Review & Proceed to Demo Payment"}
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirmCancelOpen}
        title="Cancel Print Order?"
        message="Cancelling discards this pending order and prevents any print job from reaching the shop printer."
        confirmLabel="Yes, Cancel Order"
        danger
        onConfirm={handleCancelOrder}
        onCancel={() => setConfirmCancelOpen(false)}
      />
    </div>
  );
}
