export function SeverityBadge({ severity }: { severity: string }) {
  const norm = severity.toLowerCase();
  const styles =
    norm === "critical"
      ? "bg-rose-100 text-rose-800 border-rose-200"
      : norm === "high"
      ? "bg-rose-50 text-rose-700 border-rose-200/80"
      : norm === "medium"
      ? "bg-amber-50 text-amber-700 border-amber-200/80"
      : "bg-emerald-50 text-emerald-700 border-emerald-200/80";

  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-md text-[11.5px] font-medium border capitalize ${styles}`}
    >
      {norm}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const norm = status.toLowerCase();
  const label =
    norm === "review_needed"
      ? "Review Needed"
      : norm === "completed_with_errors"
      ? "Partial Errors"
      : norm.charAt(0).toUpperCase() + norm.slice(1);

  const styles =
    norm === "flagged" || norm === "failed"
      ? "bg-rose-50 text-rose-700 border-rose-200/80"
      : norm === "review_needed" || norm === "completed_with_errors"
      ? "bg-amber-50 text-amber-700 border-amber-200/80"
      : "bg-emerald-50 text-emerald-700 border-emerald-200/80";

  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-md text-[11.5px] font-medium border ${styles}`}
    >
      {label}
    </span>
  );
}

export function SourceBadge({ source }: { source: string }) {
  const isSim = source === "synthetic";
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium border ${
        isSim
          ? "bg-slate-100 text-slate-600 border-slate-200"
          : "bg-blue-50 text-blue-700 border-blue-200"
      }`}
    >
      {isSim ? "Synthetic" : source === "uploaded" ? "Uploaded" : "Production"}
    </span>
  );
}
