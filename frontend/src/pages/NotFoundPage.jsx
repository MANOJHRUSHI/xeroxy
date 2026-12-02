import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-md px-4 py-16 text-center">
      <div className="rounded-xl border border-[#dfdbd0] bg-white p-8 shadow-xs">
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#6b7280]">404</p>
        <h1 className="mt-2 text-2xl font-bold text-[#14171d]">Page not found</h1>
        <p className="mt-2 text-sm text-[#4b5262]">
          The address you entered does not match a shop counter or dashboard route.
        </p>
        <Link
          to="/"
          className="mt-6 inline-flex min-h-[44px] items-center justify-center rounded-lg bg-[#0f4c81] px-5 py-2 text-sm font-semibold text-white hover:bg-[#0a3861]"
        >
          Back to Home
        </Link>
      </div>
    </div>
  );
}
