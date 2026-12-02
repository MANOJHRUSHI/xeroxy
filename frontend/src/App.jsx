import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./hooks/useAuth";
import { AppLayout } from "./layouts/AppLayout";
import { ProtectedRoute } from "./routes/ProtectedRoute";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterCustomerPage } from "./pages/RegisterCustomerPage";
import { RegisterShopPage } from "./pages/RegisterShopPage";
import { ShopPrintPage } from "./pages/customer/ShopPrintPage";
import { CustomerOrdersPage } from "./pages/customer/CustomerOrdersPage";
import { OwnerDashboardPage } from "./pages/owner/OwnerDashboardPage";
import { AdminDashboardPage } from "./pages/admin/AdminDashboardPage";
import { NotFoundPage } from "./pages/NotFoundPage";

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppLayout>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register-customer" element={<RegisterCustomerPage />} />
            <Route path="/register-shop" element={<RegisterShopPage />} />
            <Route path="/shop/:shopCode" element={<ShopPrintPage />} />

            <Route
              path="/customer/orders"
              element={
                <ProtectedRoute allowedRoles={["CUSTOMER"]}>
                  <CustomerOrdersPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/owner"
              element={
                <ProtectedRoute allowedRoles={["SHOP_OWNER", "STAFF"]}>
                  <OwnerDashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin"
              element={
                <ProtectedRoute allowedRoles={["SUPER_ADMIN"]}>
                  <AdminDashboardPage />
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </AppLayout>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
