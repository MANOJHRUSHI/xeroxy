import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { FileUp, CheckCircle2, XCircle, Loader2, RefreshCw, ShieldAlert } from "lucide-react";
import { api, getApiError } from "../../services/api";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { StatusBadge } from "../../components/StatusBadge";

export function ShopPrintPage() {
  const { shopCode } = useParams();
  const normalizedCode = (shopCode || "").toUpperCase();

  const [shop, setShop] = useState(null);
  const [shopLoading, setShopLoading] = useState(true);
  const [shopError, setShopError] = useState("");

  // Upload & Options state
  const [uploading, setUploading] = useState(false);
  const [uploadInfo, setUploadInfo] = useState(null);
  const [pageMode, setPageMode] = useState("ALL");
  const [customRange, setCustomRange] = useState("1-1");
  const [colorMode, setColorMode] = useState("BW");
  const [duplexMode, setDuplexMode] = useState("SINGLE");
  const [paperSize, setPaperSize] = useState("A4");
  const [copies, setCopies] = useState(1);

  const [quote, setQuote] = useState(null);
  const [quoting, setQuoting] = useState(false);
  const [formError, setFormError] = useState("");

  // Order & Demo Payment state
  const [order, setOrder] = useState(null);
  const [creatingOrder, setCreatingOrder] = useState(false);
  const [paymentStage, setPaymentStage] = useState("IDLE"); // IDLE | PROCESSING | SUCCESS | FAILED | CANCELLED
  const [paymentResult, setPaymentResult] = useState(null);
  const [liveStatus, setLiveStatus] = useState(null);
  const [confirmCancelOpen, setConfirmCancelOpen] = useState(false);

  useEffect(() => {
    setShopLoading(true);
    setShopError("");
    api
      .get(`/shops/public/${normalizedCode}`)
      .then((res) => setShop(res.data))
      .catch((err) => setShopError(getApiError(err, "Shop not found.")))
      .finally(() => setShopLoading(false));
  }, [normalizedCode]);

  const effectiveRangeSpec = pageMode === "ALL" ? "ALL" : customRange;

  useEffect(() => {
    if (!uploadInfo || !shop) return;
    const timer = setTimeout(() => {
      calculateQuote();
    }, 250);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uploadInfo, pageMode, customRange, colorMode, duplexMode, paperSize, copies]);

  async function handleFileChange(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setFormError("");
    setQuote(null);
    setOrder(null);
    setPaymentStage("IDLE");
    setPaymentResult(null);
    setUploading(true);

    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api.post(`/customer/shops/${normalizedCode}/upload-pdf`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setUploadInfo(res.data);
      setCustomRange(`1-${res.data.total_pdf_pages}`);
    } catch (err) {
      setFormError(getApiError(err, "Failed to upload PDF."));
      setUploadInfo(null);
    } finally {
      setUploading(false);
    }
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
        copies: Number(copies),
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
        copies: Number(copies),
      });
      setOrder(res.data);
      setPaymentStage("IDLE");
    } catch (err) {
      setFormError(getApiError(err, "Could not create order."));
    } finally {
      setCreatingOrder(false);
    }
  }

  async function handleDemoPay() {
    if (!order) return;
    setPaymentStage("PROCESSING");
    setFormError("");
    try {
      // Short simulated processing delay for clear demo feedback
      await new Promise((resolve) => setTimeout(resolve, 1100));
      const res = await api.post("/payments/demo/pay", {
        order_code: order.order_code,
        order_access_token: order.order_access_token,
        expected_amount: order.amount,
        payment_method: "DEMO_GATEWAY",
        simulate_outcome: "SUCCESS",
      });
      setPaymentResult(res.data);
      setPaymentStage("SUCCESS");
      await refreshOrderStatus(order.order_code, order.order_access_token);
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

  async function refreshOrderStatus(code = order?.order_code, token = order?.order_access_token) {
    if (!code || !token) return;
    try {
      const res = await api.get(`/customer/orders/${code}`, {
        params: { order_access_token: token },
      });
      setLiveStatus(res.data);
    } catch (err) {
      setFormError(getApiError(err, "Could not refresh order status."));
    }
  }

  if (shopLoading) {
    return <div className="p-8 text-center text-sm text-slate-500">Loading shop details...</div>;
  }

  if (shopError || !shop) {
    return (
      <div className="mx-auto max-w-md px-4 py-12">
        <div className="rounded-xl border border-rose-200 bg-white p-6 text-center">
          <XCircle className="mx-auto h-10 w-10 text-rose-600" />
          <h1 className="mt-3 text-lg font-bold text-slate-900">Shop Unavailable</h1>
          <p className="mt-1 text-sm text-slate-600">{shopError || "Invalid QR code."}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-6 sm:py-10">
      {/* Shop Header Card */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <span className="font-mono text-xs font-semibold text-blue-600">{shop.shop_code}</span>
            <h1 className="text-xl font-bold text-slate-900">{shop.name}</h1>
            <p className="mt-0.5 text-xs text-slate-500">{shop.address}</p>
          </div>
          <StatusBadge status={shop.is_active ? "ACTIVE" : "SUSPENDED"} />
        </div>
        <div className="mt-4 flex flex-wrap gap-2 text-xs text-slate-600">
          <span className="rounded-md bg-slate-100 px-2.5 py-1">
            B&amp;W: {shop.pricing.currency} {shop.pricing.bw_per_page}/pg
          </span>
          {shop.supports_color && (
            <span className="rounded-md bg-slate-100 px-2.5 py-1">
              Color: {shop.pricing.currency} {shop.pricing.color_per_page}/pg
            </span>
          )}
          {shop.supports_duplex && <span className="rounded-md bg-slate-100 px-2.5 py-1">Double-Sided</span>}
          {shop.supports_a3 && <span className="rounded-md bg-slate-100 px-2.5 py-1">A3 Supported</span>}
        </div>
      </div>

      {!shop.is_active && (
        <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          This shop is currently deactivated and not accepting print orders.
        </div>
      )}

      {formError && (
        <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {formError}
        </div>
      )}

      {/* Payment & Post-Payment Screen */}
      {order ? (
        <div className="mt-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900 flex items-start gap-2.5">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-amber-700" />
            <div>
              <strong>DEMO PAYMENT MODE:</strong> This is a simulated payment for prototype testing. No real money is collected, and no card/UPI credentials are requested.
            </div>
          </div>

          {paymentStage === "PROCESSING" && (
            <div className="py-10 text-center">
              <Loader2 className="mx-auto h-10 w-10 animate-spin text-blue-600" />
              <h2 className="mt-4 text-lg font-bold text-slate-900">Processing Demo Payment...</h2>
              <p className="mt-1 text-sm text-slate-500">Verifying order {order.order_code} with backend</p>
            </div>
          )}

          {paymentStage === "SUCCESS" && paymentResult && (
            <div className="mt-5 space-y-4">
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-5 text-center">
                <CheckCircle2 className="mx-auto h-11 w-11 text-emerald-600" />
                <h2 className="mt-2 text-xl font-bold text-emerald-950">Demo Payment Successful</h2>
                <p className="mt-1 text-sm text-emerald-800">{paymentResult.message}</p>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-600">Order ID</span>
                  <span className="font-mono font-semibold text-slate-900">{order.order_code}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">Demo Transaction ID</span>
                  <span className="font-mono text-slate-900">{paymentResult.transaction_id}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">Print Job ID</span>
                  <span className="font-mono font-bold text-blue-700">
                    {liveStatus?.job_code || paymentResult.job_code}
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-slate-600">Job Status</span>
                  <StatusBadge status={liveStatus?.job_status || paymentResult.job_status} />
                </div>
              </div>

              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => refreshOrderStatus()}
                  className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <RefreshCw className="h-4 w-4" />
                  Refresh Print Status
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setOrder(null);
                    setUploadInfo(null);
                    setQuote(null);
                    setPaymentResult(null);
                    setLiveStatus(null);
                    setPaymentStage("IDLE");
                  }}
                  className="flex-1 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  Print Another PDF
                </button>
              </div>
            </div>
          )}

          {paymentStage === "CANCELLED" && (
            <div className="mt-5 text-center space-y-4">
              <XCircle className="mx-auto h-10 w-10 text-slate-500" />
              <h2 className="text-lg font-bold text-slate-900">Order Cancelled</h2>
              <p className="text-sm text-slate-600">
                Order <span className="font-mono">{order.order_code}</span> was cancelled. No print job was created.
              </p>
              <button
                type="button"
                onClick={() => {
                  setOrder(null);
                  setPaymentStage("IDLE");
                }}
                className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
              >
                Back to Print Settings
              </button>
            </div>
          )}

          {(paymentStage === "IDLE" || paymentStage === "FAILED") && (
            <div className="mt-5 space-y-5">
              <div>
                <h2 className="text-lg font-bold text-slate-900">Order Review &amp; Demo Payment</h2>
                <p className="text-xs text-slate-500 font-mono mt-0.5">Order: {order.order_code}</p>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-600">Document</span>
                  <span className="font-medium text-slate-900">{uploadInfo?.original_filename}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">Pages × Copies</span>
                  <span>
                    {quote?.selected_page_count} pages × {copies}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-600">Settings</span>
                  <span>
                    {colorMode} · {duplexMode} · {paperSize}
                  </span>
                </div>
                <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-bold text-slate-900">
                  <span>Total Amount (DEMO)</span>
                  <span>
                    {order.currency} {order.amount}
                  </span>
                </div>
              </div>

              <div className="flex flex-col gap-3 sm:flex-row">
                <button
                  type="button"
                  onClick={handleDemoPay}
                  className="flex-1 rounded-xl bg-emerald-600 px-5 py-3 text-sm font-bold text-white hover:bg-emerald-700"
                >
                  Pay Now (Demo Payment)
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmCancelOpen(true)}
                  className="rounded-xl border border-rose-300 bg-white px-5 py-3 text-sm font-semibold text-rose-700 hover:bg-rose-50"
                >
                  Cancel Order
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Upload & Options Form */
        <div className="mt-5 space-y-5">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h2 className="text-base font-bold text-slate-900">1. Upload PDF Document</h2>
            <label className="mt-3 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-6 text-center hover:border-blue-400 hover:bg-blue-50/40">
              <FileUp className="h-8 w-8 text-blue-600" />
              <span className="mt-2 text-sm font-semibold text-slate-800">
                {uploading ? "Uploading and verifying PDF..." : "Tap to select a PDF file"}
              </span>
              <span className="mt-1 text-xs text-slate-500">PDF only · Max 25 MB</span>
              <input
                type="file"
                accept="application/pdf,.pdf"
                disabled={!shop.is_active || uploading}
                onChange={handleFileChange}
                className="hidden"
              />
            </label>

            {uploadInfo && (
              <div className="mt-3 flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm">
                <span className="font-medium text-emerald-900 truncate pr-2">
                  {uploadInfo.original_filename}
                </span>
                <span className="shrink-0 font-semibold text-emerald-800">
                  {uploadInfo.total_pdf_pages} pages detected
                </span>
              </div>
            )}
          </div>

          {uploadInfo && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
              <h2 className="text-base font-bold text-slate-900">2. Printing Options</h2>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Color Mode
                  </label>
                  <select
                    value={colorMode}
                    onChange={(e) => setColorMode(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="BW">Black &amp; White</option>
                    {shop.supports_color && <option value="COLOR">Color</option>}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Sides
                  </label>
                  <select
                    value={duplexMode}
                    onChange={(e) => setDuplexMode(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="SINGLE">Single-Sided</option>
                    {shop.supports_duplex && <option value="DOUBLE">Double-Sided</option>}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Paper Size
                  </label>
                  <select
                    value={paperSize}
                    onChange={(e) => setPaperSize(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="A4">A4</option>
                    {shop.supports_a3 && <option value="A3">A3</option>}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Copies (1–100)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={copies}
                    onChange={(e) => setCopies(Math.max(1, Math.min(100, Number(e.target.value) || 1)))}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Page Range
                </label>
                <div className="mt-1.5 flex gap-4 text-sm">
                  <label className="inline-flex items-center gap-2">
                    <input
                      type="radio"
                      checked={pageMode === "ALL"}
                      onChange={() => setPageMode("ALL")}
                    />
                    All pages (1–{uploadInfo.total_pdf_pages})
                  </label>
                  <label className="inline-flex items-center gap-2">
                    <input
                      type="radio"
                      checked={pageMode === "CUSTOM"}
                      onChange={() => setPageMode("CUSTOM")}
                    />
                    Custom range
                  </label>
                </div>
                {pageMode === "CUSTOM" && (
                  <input
                    type="text"
                    value={customRange}
                    onChange={(e) => setCustomRange(e.target.value)}
                    placeholder="e.g. 1-3, 5"
                    className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                )}
              </div>

              {quoting && <p className="text-xs text-slate-500">Calculating authoritative price...</p>}

              {quote && (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm space-y-1.5">
                  <div className="flex justify-between text-slate-600">
                    <span>Selected pages ({quote.selected_pages_preview})</span>
                    <span>
                      {quote.selected_page_count} × {quote.copies} copies @ {quote.currency}{" "}
                      {quote.effective_page_rate}/pg
                    </span>
                  </div>
                  <div className="flex justify-between text-slate-600">
                    <span>Pages subtotal</span>
                    <span>
                      {quote.currency} {quote.pages_subtotal}
                    </span>
                  </div>
                  {Number(quote.duplex_or_sided_fee) > 0 && (
                    <div className="flex justify-between text-slate-600">
                      <span>Sided fee</span>
                      <span>
                        {quote.currency} {quote.duplex_or_sided_fee}
                      </span>
                    </div>
                  )}
                  {Number(quote.copy_handling_fee) > 0 && (
                    <div className="flex justify-between text-slate-600">
                      <span>Copy handling fee</span>
                      <span>
                        {quote.currency} {quote.copy_handling_fee}
                      </span>
                    </div>
                  )}
                  {Number(quote.minimum_adjustment) > 0 && (
                    <div className="flex justify-between text-slate-600">
                      <span>Minimum order adjustment</span>
                      <span>
                        {quote.currency} {quote.minimum_adjustment}
                      </span>
                    </div>
                  )}
                  <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-bold text-slate-900">
                    <span>Final Total</span>
                    <span>
                      {quote.currency} {quote.final_amount}
                    </span>
                  </div>

                  <button
                    type="button"
                    disabled={creatingOrder}
                    onClick={handleProceedToPayment}
                    className="mt-3 w-full rounded-xl bg-blue-600 px-4 py-3 text-sm font-bold text-white hover:bg-blue-700 disabled:opacity-60"
                  >
                    {creatingOrder ? "Creating Order..." : "Review & Proceed to Demo Payment"}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      <ConfirmDialog
        open={confirmCancelOpen}
        title="Cancel Print Order?"
        message="Cancelling will discard this pending order and no print job will be sent to the shop."
        confirmLabel="Yes, Cancel Order"
        danger
        onConfirm={handleCancelOrder}
        onCancel={() => setConfirmCancelOpen(false)}
      />
    </div>
  );
}
