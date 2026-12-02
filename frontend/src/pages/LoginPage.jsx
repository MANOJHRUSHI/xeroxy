import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, getApiError } from "../services/api";
import { useAuth } from "../hooks/useAuth";

export function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const { saveAuth } = useAuth();
  const navigate = useNavigate();

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await api.post("/auth/login", { email, password });
      saveAuth(res.data);
      const role = res.data.user.role;
      if (role === "SHOP_OWNER" || role === "STAFF") navigate("/owner");
      else if (role === "SUPER_ADMIN") navigate("/admin");
      else navigate("/customer/orders");
    } catch (err) {
      setError(getApiError(err, "Sign in failed. Check your email and password."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="sp-enter rounded-xl border border-[#dfdbd0] bg-white p-6 shadow-xs sm:p-8">
        <h1 className="text-2xl font-bold text-[#14171d]">Sign in to SmartPrint QR</h1>
        <p className="mt-1.5 text-sm text-[#4b5262]">
          Access your Shop Dashboard, Staff Portal, Customer Orders, or Admin Console.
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
          <div>
            <label htmlFor="login-email" className="block text-sm font-semibold text-[#14171d]">
              Email Address
            </label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@printshop.com"
              className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm text-[#14171d] focus:border-[#0f4c81] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="login-password" className="block text-sm font-semibold text-[#14171d]">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm text-[#14171d] focus:border-[#0f4c81] focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="min-h-[46px] w-full rounded-lg bg-[#0f4c81] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#0a3861] disabled:opacity-60"
          >
            {submitting ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="mt-6 flex flex-wrap justify-between gap-2 border-t border-[#dfdbd0] pt-4 text-xs text-[#4b5262]">
          <Link to="/register-shop" className="font-semibold text-[#0f4c81] hover:underline">
            Register a Print Shop
          </Link>
          <Link to="/register-customer" className="font-semibold text-[#0f4c81] hover:underline">
            Create Customer Account
          </Link>
        </div>
      </div>
    </div>
  );
}
