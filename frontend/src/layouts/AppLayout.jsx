import { Link, useNavigate } from "react-router-dom";
import { Printer, LogOut } from "lucide-react";
import { useAuth } from "../hooks/useAuth";

export function AppLayout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/login");
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <header className="border-b border-slate-200 bg-white sticky top-0 z-30">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 text-slate-900 font-bold text-lg">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white">
              <Printer className="h-5 w-5" />
            </span>
            <span>SmartPrint QR</span>
          </Link>

          <nav className="flex items-center gap-3 text-sm">
            {!user && (
              <>
                <Link to="/register-shop" className="font-medium text-slate-700 hover:text-blue-600">
                  Register Shop
                </Link>
                <Link
                  to="/login"
                  className="rounded-lg bg-blue-600 px-3.5 py-1.5 font-semibold text-white hover:bg-blue-700"
                >
                  Login
                </Link>
              </>
            )}

            {user && (
              <>
                {(user.role === "SHOP_OWNER" || user.role === "STAFF") && (
                  <Link to="/owner" className="font-medium text-slate-700 hover:text-blue-600">
                    Shop Dashboard
                  </Link>
                )}
                {user.role === "SUPER_ADMIN" && (
                  <Link to="/admin" className="font-medium text-slate-700 hover:text-blue-600">
                    Super Admin
                  </Link>
                )}
                {user.role === "CUSTOMER" && (
                  <Link to="/customer/orders" className="font-medium text-slate-700 hover:text-blue-600">
                    My Orders
                  </Link>
                )}
                <span className="hidden sm:inline text-xs text-slate-500 border-l border-slate-200 pl-3">
                  {user.full_name} ({user.role})
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Logout
                </button>
              </>
            )}
          </nav>
        </div>
      </header>
      <main className="flex-1">{children}</main>
    </div>
  );
}
