import { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Download } from "lucide-react";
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
        <div className="sp-enter rounded-xl border border-[#bbf7d0] bg-white p-6 shadow-xs sm:p-8 text-center">
          <CheckCircle2 className="mx-auto h-11 w-11 text-[#15803d]" />
          <h1 className="mt-3 text-2xl font-bold text-[#14171d]">Shop Registered</h1>
          <p className="mt-1.5 text-sm text-[#4b5262]">
            Assigned Shop Code:{" "}
            <span className="font-mono font-bold text-[#0f4c81]">{createdShop.shop_code}</span>
          </p>

          <div className="mt-6 flex flex-col items-center rounded-xl border border-[#dfdbd0] bg-[#f6f4ee] p-5">
            <img
              src={createdShop.qr_download_url}
              alt={`${createdShop.shop_code} QR Code`}
              className="h-48 w-48 rounded-lg border border-[#dfdbd0] bg-white p-2"
            />
            <p className="mt-3 font-mono text-xs text-[#4b5262] break-all">{createdShop.qr_target_url}</p>
            <a
              href={createdShop.qr_download_url}
              download={`${createdShop.shop_code}_qr.png`}
              className="mt-4 inline-flex min-h-[44px] items-center gap-2 rounded-lg border border-[#c8c2b4] bg-white px-4 py-2 text-sm font-semibold text-[#14171d] transition hover:bg-[#ede9df]/60"
            >
              <Download className="h-4 w-4" />
              Download Shop QR Code
            </a>
          </div>

          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link
              to={`/shop/${createdShop.shop_code}`}
              className="inline-flex min-h-[44px] items-center rounded-lg border border-[#bdd3e8] bg-[#eaf1f8] px-4 py-2 text-sm font-semibold text-[#0f4c81] hover:bg-[#d6e4f2]"
            >
              Open Customer Page
            </Link>
            <Link
              to="/owner"
              className="inline-flex min-h-[44px] items-center rounded-lg bg-[#0f4c81] px-5 py-2 text-sm font-semibold text-white hover:bg-[#0a3861]"
            >
              Open Shop Dashboard
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-10">
      <div className="sp-enter rounded-xl border border-[#dfdbd0] bg-white p-6 shadow-xs sm:p-8">
        <h1 className="text-2xl font-bold text-[#14171d]">Register Your Print Shop</h1>
        <p className="mt-1.5 text-sm text-[#4b5262]">
          Receive your Shop Code, counter QR PNG, pricing table, and Windows Print Agent credentials.
        </p>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-[#fecaca] bg-[#fee2e2] px-3.5 py-2.5 text-sm font-medium text-[#991b1b]"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="shop-name" className="block text-sm font-semibold text-[#14171d]">
                Shop Name
              </label>
              <input
                id="shop-name"
                type="text"
                required
                minLength={2}
                value={form.shop_name}
                onChange={(e) => setForm({ ...form, shop_name: e.target.value })}
                className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="owner-name" className="block text-sm font-semibold text-[#14171d]">
                Owner Name
              </label>
              <input
                id="owner-name"
                type="text"
                required
                minLength={2}
                value={form.owner_name}
                onChange={(e) => setForm({ ...form, owner_name: e.target.value })}
                className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="shop-mobile" className="block text-sm font-semibold text-[#14171d]">
                Mobile Number
              </label>
              <input
                id="shop-mobile"
                type="tel"
                required
                minLength={8}
                value={form.mobile}
                onChange={(e) => setForm({ ...form, mobile: e.target.value })}
                className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="shop-email" className="block text-sm font-semibold text-[#14171d]">
                Email Address
              </label>
              <input
                id="shop-email"
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="shop-address" className="block text-sm font-semibold text-[#14171d]">
              Shop Address
            </label>
            <textarea
              id="shop-address"
              required
              minLength={5}
              rows={2}
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
              className="mt-1.5 w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2.5 text-sm focus:border-[#0f4c81] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="shop-password" className="block text-sm font-semibold text-[#14171d]">
              Owner Password
            </label>
            <input
              id="shop-password"
              type="password"
              required
              minLength={8}
              maxLength={72}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
            />
            <p className="mt-1 text-xs text-[#6b7280]">Minimum 8 characters.</p>
          </div>

          <fieldset className="rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-3.5">
            <legend className="px-1 text-xs font-semibold uppercase tracking-wider text-[#4b5262]">
              Printer Capabilities
            </legend>
            <div className="mt-1 flex flex-wrap gap-5 text-sm text-[#14171d]">
              <label className="inline-flex min-h-[36px] items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.supports_color}
                  onChange={(e) => setForm({ ...form, supports_color: e.target.checked })}
                  className="h-4 w-4 accent-[#0f4c81]"
                />
                Color Printing
              </label>
              <label className="inline-flex min-h-[36px] items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.supports_duplex}
                  onChange={(e) => setForm({ ...form, supports_duplex: e.target.checked })}
                  className="h-4 w-4 accent-[#0f4c81]"
                />
                Double-Sided
              </label>
              <label className="inline-flex min-h-[36px] items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.supports_a3}
                  onChange={(e) => setForm({ ...form, supports_a3: e.target.checked })}
                  className="h-4 w-4 accent-[#0f4c81]"
                />
                A3 Paper Support
              </label>
            </div>
          </fieldset>

          <button
            type="submit"
            disabled={submitting}
            className="min-h-[46px] w-full rounded-lg bg-[#0f4c81] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#0a3861] disabled:opacity-60"
          >
            {submitting ? "Registering Shop..." : "Register Shop & Generate QR"}
          </button>
        </form>
      </div>
    </div>
  );
}
