import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, getApiError } from "../services/api";
import { useAuth } from "../hooks/useAuth";

export function RegisterCustomerPage() {
  const [form, setForm] = useState({ full_name: "", email: "", mobile: "", password: "" });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const { saveAuth } = useAuth();
  const navigate = useNavigate();

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await api.post("/auth/register-customer", form);
      saveAuth(res.data);
      navigate("/customer/orders");
    } catch (err) {
      setError(getApiError(err, "Registration failed."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="sp-enter rounded-xl border border-[#dfdbd0] bg-white p-6 shadow-xs sm:p-8">
        <h1 className="text-2xl font-bold text-[#14171d]">Create Customer Account</h1>
        <p className="mt-1.5 text-sm text-[#4b5262]">
          Optional account to view past orders and job statuses across any shop. Guest printing works without signing up.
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
            <label htmlFor="cust-name" className="block text-sm font-semibold text-[#14171d]">
              Full Name
            </label>
            <input
              id="cust-name"
              type="text"
              required
              minLength={2}
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="cust-mobile" className="block text-sm font-semibold text-[#14171d]">
              Mobile Number
            </label>
            <input
              id="cust-mobile"
              type="tel"
              required
              minLength={8}
              value={form.mobile}
              onChange={(e) => setForm({ ...form, mobile: e.target.value })}
              className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="cust-email" className="block text-sm font-semibold text-[#14171d]">
              Email Address
            </label>
            <input
              id="cust-email"
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="mt-1.5 min-h-[44px] w-full rounded-lg border border-[#c8c2b4] bg-white px-3.5 py-2 text-sm focus:border-[#0f4c81] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="cust-password" className="block text-sm font-semibold text-[#14171d]">
              Password
            </label>
            <input
              id="cust-password"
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
          <button
            type="submit"
            disabled={submitting}
            className="min-h-[46px] w-full rounded-lg bg-[#0f4c81] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#0a3861] disabled:opacity-60"
          >
            {submitting ? "Creating Account..." : "Create Account"}
          </button>
        </form>

        <p className="mt-5 border-t border-[#dfdbd0] pt-4 text-center text-xs text-[#4b5262]">
          Already registered?{" "}
          <Link to="/login" className="font-semibold text-[#0f4c81] hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
