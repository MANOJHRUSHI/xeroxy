import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, clearStoredAuth, registerAuthCallbacks } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const raw = localStorage.getItem("smartprint_user");
    return raw ? JSON.parse(raw) : null;
  });
  const [loading, setLoading] = useState(Boolean(localStorage.getItem("smartprint_access_token")));

  const logout = useCallback(async ({ skipServer = false } = {}) => {
    const refreshToken = localStorage.getItem("smartprint_refresh_token");
    const accessToken = localStorage.getItem("smartprint_access_token");
    clearStoredAuth();
    setUser(null);

    if (!skipServer && (refreshToken || accessToken)) {
      try {
        await api.post(
          "/auth/logout",
          refreshToken ? { refresh_token: refreshToken } : {},
          {
            _skipAuthRefresh: true,
            _skipAuthHeader: true,
            headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
          }
        );
      } catch {
        // Best-effort token revocation; local session is already cleared.
      }
    }
  }, []);

  useEffect(() => {
    registerAuthCallbacks({
      onTokenRefreshed: (data) => {
        if (data?.user) {
          setUser(data.user);
        }
      },
      onAuthCleared: () => {
        setUser(null);
      },
    });
  }, []);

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
        logout({ skipServer: true });
      })
      .finally(() => setLoading(false));
  }, [logout]);

  function saveAuth(tokenPayload) {
    localStorage.setItem("smartprint_access_token", tokenPayload.access_token);
    localStorage.setItem("smartprint_refresh_token", tokenPayload.refresh_token);
    localStorage.setItem("smartprint_user", JSON.stringify(tokenPayload.user));
    setUser(tokenPayload.user);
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
