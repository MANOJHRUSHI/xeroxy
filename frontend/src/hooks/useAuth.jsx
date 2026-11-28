import { createContext, useContext, useEffect, useState } from "react";
import { api } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const raw = localStorage.getItem("smartprint_user");
    return raw ? JSON.parse(raw) : null;
  });
  const [loading, setLoading] = useState(Boolean(localStorage.getItem("smartprint_access_token")));

  useEffect(() => {
    const token = localStorage.getItem("smartprint_access_token");
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .get("/auth/me")
      .then((res) => {
        setUser(res.data);
        localStorage.setItem("smartprint_user", JSON.stringify(res.data));
      })
      .catch(() => {
        logout();
      })
      .finally(() => setLoading(false));
  }, []);

  function saveAuth(tokenPayload) {
    localStorage.setItem("smartprint_access_token", tokenPayload.access_token);
    localStorage.setItem("smartprint_refresh_token", tokenPayload.refresh_token);
    localStorage.setItem("smartprint_user", JSON.stringify(tokenPayload.user));
    setUser(tokenPayload.user);
  }

  function logout() {
    localStorage.removeItem("smartprint_access_token");
    localStorage.removeItem("smartprint_refresh_token");
    localStorage.removeItem("smartprint_user");
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, loading, saveAuth, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
