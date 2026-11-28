import { useState } from "react";
import { Link } from "react-router-dom";
import { Download, CheckCircle2 } from "lucide-react";
import { api, getApiError } from "../services/api";
import { useAuth } from "../hooks/useAuth";

export function RegisterShopPage() {
  const [form, setForm] = useState({
    shop_name: "",
    owner_name: "",
    mobile: "",
    email: "",
    address: "",
    password: "",
    supports_a3: false,
    supports_color: true,
    supports_duplex: true,
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [createdShop, setCreatedShop] = useState(null);
  const { saveAuth } = useAuth();

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await api.post("/auth/register-shop", form);
      saveAuth(res.data);
      setCreatedShop(res.data);
    } catch (err) {
      setError(getApiError(err, "Shop registration failed."));
    } finally {
      setSubmitting(false);
    }
  }

  if (createdShop) {
    return (
      <div className="mx-auto max-w-xl px-4 py-10">
        <div className="rounded-2xl border border-emerald-200 bg-white p-6 shadow-xs sm:p-8 text-center">
          <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
          <h1 className="mt-3 text-2xl font-bold text-slate-900">Shop Registered Successfully!</h1>
          <p className="mt-1 text-sm text-slate-600">
            Your unique Shop ID is{" "}
            <span className="font-mono font-bold text-slate-900">{createdShop.shop_code}</span>
          </p>

          <div className="mt-6 flex flex-col items-center rounded-xl border border-slate-200 bg-slate-50 p-5">
            <img
              src={createdShop.qr_download_url}
              alt={`${createdShop.shop_code} QR Code`}
              className="h-48 w-48 rounded-lg border border-slate-200 bg-white p-2"
            />
            <p className="mt-3 text-xs text-slate-500 break-all">{createdShop.qr_target_url}</p>
            <a
              href={createdShop.qr_download_url}
              download={`${createdShop.shop_code}_qr.png`}
              className="mt-4 inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100"
            >
              <Download className="h-4 w-4" />
              Download Shop QR Code
            </a>
          </div>

          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link
              to={`/shop/${createdShop.shop_code}`}
              className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2 text-sm font-semibold text-blue-700 hover:bg-blue-100"
            >
              Preview Customer Page
            </Link>
            <Link
              to="/owner"
              className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700"
            >
              Go to Owner Dashboard
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-10">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-8">
        <h1 className="text-2xl font-bold text-slate-900">Register Your Print Shop</h1>
        <p className="mt-1 text-sm text-slate-600">
          Get your unique Shop ID, QR code, pricing dashboard, and Print Agent credentials.
        </p>

        {error && (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium text-slate-700">Shop Name</label>
              <input
                type="text"
                required
                minLength={2}
                value={form.shop_name}
                onChange={(e) => setForm({ ...form, shop_name: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700">Owner Name</label>
              <input
                type="text"
                required
                minLength={2}
                value={form.owner_name}
                onChange={(e) => setForm({ ...form, owner_name: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium text-slate-700">Mobile Number</label>
              <input
                type="tel"
                required
                minLength={8}
                value={form.mobile}
                onChange={(e) => setForm({ ...form, mobile: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700">Email</label>
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700">Shop Address</label>
            <textarea
              required
              minLength={5}
              rows={2}
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700">Password (min 8 chars)</label>
            <input
              type="password"
              required
              minLength={8}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>

          <div className="flex flex-wrap gap-5 pt-2 text-sm text-slate-700">
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.supports_color}
                onChange={(e) => setForm({ ...form, supports_color: e.target.checked })}
              />
              Color Printing
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.supports_duplex}
                onChange={(e) => setForm({ ...form, supports_duplex: e.target.checked })}
              />
              Double-Sided
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.supports_a3}
                onChange={(e) => setForm({ ...form, supports_a3: e.target.checked })}
              />
              A3 Paper Support
            </label>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            {submitting ? "Registering Shop..." : "Register Shop & Generate QR"}
          </button>
        </form>
      </div>
    </div>
  );
}
