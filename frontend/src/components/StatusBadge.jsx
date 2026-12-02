const COLOR_MAP = {
  QUEUED: "bg-[#eaf1f8] text-[#0f4c81] border-[#bdd3e8]",
  PROCESSING: "bg-[#e0f2fe] text-[#0369a1] border-[#bae6fd]",
  SUBMITTED_TO_SPOOLER: "bg-[#fef3c7] text-[#92400e] border-[#fde68a]",
  COMPLETED: "bg-[#dcfce7] text-[#166534] border-[#bbf7d0]",
  SUCCESS: "bg-[#dcfce7] text-[#166534] border-[#bbf7d0]",
  PAID: "bg-[#dcfce7] text-[#166534] border-[#bbf7d0]",
  ACTIVE: "bg-[#dcfce7] text-[#166534] border-[#bbf7d0]",
  ONLINE: "bg-[#dcfce7] text-[#166534] border-[#bbf7d0]",
  TRIAL: "bg-[#e0f2fe] text-[#075985] border-[#bae6fd]",
  PENDING: "bg-[#ede9df] text-[#4b5262] border-[#dfdbd0]",
  PENDING_PAYMENT: "bg-[#ede9df] text-[#4b5262] border-[#dfdbd0]",
  PAYMENT_PENDING: "bg-[#ede9df] text-[#4b5262] border-[#dfdbd0]",
  OFFLINE: "bg-[#ede9df] text-[#4b5262] border-[#dfdbd0]",
  NEEDS_MANUAL_CHECK: "bg-[#ffedd5] text-[#9a3412] border-[#fed7aa]",
  FAILED: "bg-[#fee2e2] text-[#991b1b] border-[#fecaca]",
  CANCELLED: "bg-[#fee2e2] text-[#991b1b] border-[#fecaca]",
  SUSPENDED: "bg-[#fee2e2] text-[#991b1b] border-[#fecaca]",
  PAST_DUE: "bg-[#fef3c7] text-[#92400e] border-[#fde68a]",
  REFUND_PENDING: "bg-[#fef3c7] text-[#92400e] border-[#fde68a]",
};

export function StatusBadge({ status }) {
  const cls = COLOR_MAP[status] || "bg-[#ede9df] text-[#4b5262] border-[#dfdbd0]";
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wide ${cls}`}
    >
      {String(status || "").replaceAll("_", " ")}
    </span>
  );
}
