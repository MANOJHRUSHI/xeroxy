import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { QrCode, ShieldCheck, Printer, ArrowRight } from "lucide-react";

export function HomePage() {
  const [shopCode, setShopCode] = useState("");
  const navigate = useNavigate();

  function handleOpenShop(e) {
    e.preventDefault();
    const cleaned = shopCode.trim().toUpperCase();
    if (cleaned) {
      navigate(`/shop/${cleaned}`);
    }
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-16">
      <div className="grid gap-10 lg:grid-cols-2 lg:items-center">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700 border border-blue-200">
            <QrCode className="h-3.5 w-3.5" />
            QR-Based Smart Printing & Photocopy System
          </span>
          <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            Scan, Upload PDF, Pay, and Print Securely in Seconds
          </h1>
          <p className="mt-4 text-base text-slate-600 leading-relaxed">
            Designed for xerox shops, cyber cafes, photo studios, and campus print centres. Customers scan a shop QR code on their phone, configure print settings, complete demo payment, and send verified jobs straight to the shop&apos;s local Print Agent.
          </p>

          <form onSubmit={handleOpenShop} className="mt-6 flex flex-col gap-3 sm:flex-row">
            <input
              type="text"
              value={shopCode}
              onChange={(e) => setShopCode(e.target.value)}
              placeholder="Enter Shop Code (e.g. SHOP1001)"
              className="flex-1 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
            >
              Open Shop Page
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="mt-6 flex flex-wrap gap-3">
            <Link
              to="/register-shop"
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              Register Your Print Shop
            </Link>
            <Link
              to="/register-customer"
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              Customer Sign Up
            </Link>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <QrCode className="h-7 w-7 text-blue-600" />
            <h2 className="mt-3 font-semibold text-slate-900">Unique Shop QR</h2>
            <p className="mt-1 text-sm text-slate-600">
              Every shop receives a unique Shop ID and downloadable QR code linked to its live pricing.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <ShieldCheck className="h-7 w-7 text-emerald-600" />
            <h2 className="mt-3 font-semibold text-slate-900">Verified Demo Payment</h2>
            <p className="mt-1 text-sm text-slate-600">
              Server-validated pricing and demo transaction confirmation before any job enters the queue.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:col-span-2">
            <Printer className="h-7 w-7 text-indigo-600" />
            <h2 className="mt-3 font-semibold text-slate-900">Outbound Windows Print Agent</h2>
            <p className="mt-1 text-sm text-slate-600">
              Your shop PC stays private behind your firewall—polling securely over HTTPS, rendering PDFs reliably, and driving the Windows Print Spooler.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
