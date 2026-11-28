const COLOR_MAP = {
  QUEUED: "bg-blue-50 text-blue-700 border-blue-200",
  PROCESSING: "bg-indigo-50 text-indigo-700 border-indigo-200",
  SUBMITTED_TO_SPOOLER: "bg-amber-50 text-amber-800 border-amber-200",
  COMPLETED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  SUCCESS: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PAID: "bg-emerald-50 text-emerald-700 border-emerald-200",
  ACTIVE: "bg-emerald-50 text-emerald-700 border-emerald-200",
  ONLINE: "bg-emerald-50 text-emerald-700 border-emerald-200",
  TRIAL: "bg-sky-50 text-sky-700 border-sky-200",
  PENDING: "bg-slate-100 text-slate-700 border-slate-200",
  PENDING_PAYMENT: "bg-slate-100 text-slate-700 border-slate-200",
  PAYMENT_PENDING: "bg-slate-100 text-slate-700 border-slate-200",
  OFFLINE: "bg-slate-100 text-slate-600 border-slate-200",
  NEEDS_MANUAL_CHECK: "bg-orange-50 text-orange-800 border-orange-200",
  FAILED: "bg-rose-50 text-rose-700 border-rose-200",
  CANCELLED: "bg-rose-50 text-rose-700 border-rose-200",
  SUSPENDED: "bg-rose-50 text-rose-700 border-rose-200",
  PAST_DUE: "bg-amber-50 text-amber-800 border-amber-200",
};

export function StatusBadge({ status }) {
  const cls = COLOR_MAP[status] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {String(status || "").replaceAll("_", " ")}
    </span>
  );
}
