import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { LogOut, Menu, Printer, X } from "lucide-react";
import { useAuth } from "../hooks/useAuth";

export function AppLayout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  function handleLogout() {
    setMobileMenuOpen(false);
    logout();
    navigate("/login");
  }

  const navLinkClass = ({ isActive }) =>
    `inline-flex min-h-[40px] items-center rounded-lg px-3 py-1.5 text-sm font-semibold transition ${
      isActive
        ? "bg-[#eaf1f8] text-[#0f4c81]"
        : "text-[#4b5262] hover:bg-[#ede9df]/70 hover:text-[#14171d]"
    }`;

  return (
    <div className="min-h-screen flex flex-col bg-[#f6f4ee] text-[#14171d]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-[#0f4c81] focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to content
      </a>

      <header className="sticky top-0 z-30 border-b border-[#dfdbd0] bg-white/95 backdrop-blur-xs">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-2.5 sm:px-6">
          <Link
            to="/"
            onClick={() => setMobileMenuOpen(false)}
            className="flex items-center gap-2.5 text-[#14171d] font-bold text-base tracking-tight"
          >
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#0f4c81] text-white">
              <Printer className="h-4.5 w-4.5" />
            </span>
            <span>SmartPrint QR</span>
          </Link>

          {/* Desktop Navigation */}
          <nav className="hidden md:flex items-center gap-1.5" aria-label="Primary">
            {!user && (
              <>
                <NavLink to="/register-shop" className={navLinkClass}>
                  Register Shop
                </NavLink>
                <NavLink to="/register-customer" className={navLinkClass}>
                  Customer Sign Up
                </NavLink>
                <Link
                  to="/login"
                  className="ml-1 inline-flex min-h-[40px] items-center rounded-lg bg-[#0f4c81] px-4 py-1.5 text-sm font-semibold text-white transition hover:bg-[#0a3861]"
                >
                  Sign In
                </Link>
              </>
            )}

            {user && (
              <>
                {(user.role === "SHOP_OWNER" || user.role === "STAFF") && (
                  <NavLink to="/owner" className={navLinkClass}>
                    Shop Dashboard
                  </NavLink>
                )}
                {user.role === "SUPER_ADMIN" && (
                  <NavLink to="/admin" className={navLinkClass}>
                    Super Admin
                  </NavLink>
                )}
                {user.role === "CUSTOMER" && (
                  <NavLink to="/customer/orders" className={navLinkClass}>
                    My Orders
                  </NavLink>
                )}

                <div className="ml-2 flex items-center gap-2.5 border-l border-[#dfdbd0] pl-3">
                  <div className="text-right leading-tight">
                    <div className="text-xs font-semibold text-[#14171d]">{user.full_name}</div>
                    <div className="font-mono text-[10px] uppercase tracking-wider text-[#6b7280]">
                      {user.role.replaceAll("_", " ")}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-[#c8c2b4] bg-white px-3 py-1.5 text-xs font-semibold text-[#14171d] transition hover:bg-[#f6f4ee]"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Logout
                  </button>
                </div>
              </>
            )}
          </nav>

          {/* Mobile Menu Toggle */}
          <button
            type="button"
            aria-expanded={mobileMenuOpen}
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            className="inline-flex h-11 w-11 items-center justify-center rounded-lg border border-[#dfdbd0] bg-white text-[#14171d] md:hidden"
          >
            {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        {/* Mobile Drawer */}
        {mobileMenuOpen && (
          <div className="border-t border-[#dfdbd0] bg-white px-4 py-3 md:hidden">
            <div className="flex flex-col gap-1.5">
              {!user ? (
                <>
                  <Link
                    to="/register-shop"
                    onClick={() => setMobileMenuOpen(false)}
                    className="flex min-h-[44px] items-center rounded-lg px-3 text-sm font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
                  >
                    Register Shop
                  </Link>
                  <Link
                    to="/register-customer"
                    onClick={() => setMobileMenuOpen(false)}
                    className="flex min-h-[44px] items-center rounded-lg px-3 text-sm font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
                  >
                    Customer Sign Up
                  </Link>
                  <Link
                    to="/login"
                    onClick={() => setMobileMenuOpen(false)}
                    className="mt-1 flex min-h-[44px] items-center justify-center rounded-lg bg-[#0f4c81] px-4 text-sm font-semibold text-white"
                  >
                    Sign In
                  </Link>
                </>
              ) : (
                <>
                  <div className="px-3 py-1.5 text-xs text-[#4b5262]">
                    Signed in as <strong className="text-[#14171d]">{user.full_name}</strong> ({user.role})
                  </div>
                  {(user.role === "SHOP_OWNER" || user.role === "STAFF") && (
                    <Link
                      to="/owner"
                      onClick={() => setMobileMenuOpen(false)}
                      className="flex min-h-[44px] items-center rounded-lg px-3 text-sm font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
                    >
                      Shop Dashboard
                    </Link>
                  )}
                  {user.role === "SUPER_ADMIN" && (
                    <Link
                      to="/admin"
                      onClick={() => setMobileMenuOpen(false)}
                      className="flex min-h-[44px] items-center rounded-lg px-3 text-sm font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
                    >
                      Super Admin
                    </Link>
                  )}
                  {user.role === "CUSTOMER" && (
                    <Link
                      to="/customer/orders"
                      onClick={() => setMobileMenuOpen(false)}
                      className="flex min-h-[44px] items-center rounded-lg px-3 text-sm font-semibold text-[#14171d] hover:bg-[#f6f4ee]"
                    >
                      My Orders
                    </Link>
                  )}
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="mt-1 flex min-h-[44px] items-center justify-center gap-2 rounded-lg border border-[#c8c2b4] px-4 text-sm font-semibold text-[#14171d]"
                  >
                    <LogOut className="h-4 w-4" />
                    Logout
                  </button>
                </>
              )}
            </div>
          </div>
        )}
      </header>

      <main id="main-content" className="flex-1">
        {children}
      </main>

      <footer className="border-t border-[#dfdbd0] bg-[#ede9df]/60">
        <div className="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-4 text-xs text-[#4b5262] sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <span>SmartPrint QR · Prototype Build (Demo Payment Mode — no real money charged)</span>
          <span className="font-mono text-[11px] text-[#6b7280]">
            Windows Print Agent · PyMuPDF Page Verification
          </span>
        </div>
      </footer>
    </div>
  );
}
