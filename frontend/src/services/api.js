import axios from "axios";

const API_BASE = import.meta.env?.VITE_API_BASE_URL || "/api/v1";

const ACCESS_TOKEN_KEY = "smartprint_access_token";
const REFRESH_TOKEN_KEY = "smartprint_refresh_token";
const USER_KEY = "smartprint_user";

export const api = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
});

let activeRefreshPromise = null;
let authCallbacks = {
  onTokenRefreshed: null,
  onAuthCleared: null,
};

export function registerAuthCallbacks(callbacks) {
  authCallbacks = { ...authCallbacks, ...callbacks };
}

export function clearStoredAuth() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

function isPublicCustomerPath(pathname) {
  return (
    pathname === "/" ||
    pathname === "/login" ||
    pathname === "/register-customer" ||
    pathname === "/register-shop" ||
    pathname.startsWith("/shop/")
  );
}

function isAuthEndpoint(url = "") {
  return (
    url.includes("/auth/login") ||
    url.includes("/auth/refresh") ||
    url.includes("/auth/logout") ||
    url.includes("/auth/register-customer") ||
    url.includes("/auth/register-shop")
  );
}

async function refreshAccessTokenOnce() {
  if (activeRefreshPromise) {
    return activeRefreshPromise;
  }

  const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
  if (!refreshToken) {
    return Promise.reject(new Error("No refresh token available."));
  }

  activeRefreshPromise = axios
    .post(
      `${API_BASE}/auth/refresh`,
      { refresh_token: refreshToken },
      { timeout: 30000 }
    )
    .then((res) => {
      const data = res.data;
      if (!data?.access_token) {
        throw new Error("Refresh response missing access token.");
      }
      localStorage.setItem(ACCESS_TOKEN_KEY, data.access_token);
      if (data.refresh_token) {
        localStorage.setItem(REFRESH_TOKEN_KEY, data.refresh_token);
      }
      if (data.user) {
        localStorage.setItem(USER_KEY, JSON.stringify(data.user));
      }
      if (typeof authCallbacks.onTokenRefreshed === "function") {
        authCallbacks.onTokenRefreshed(data);
      }
      return data.access_token;
    })
    .finally(() => {
      activeRefreshPromise = null;
    });

  return activeRefreshPromise;
}

api.interceptors.request.use((config) => {
  if (config._skipAuthHeader) {
    if (config.headers) {
      delete config.headers.Authorization;
    }
    return config;
  }
  const token = localStorage.getItem(ACCESS_TOKEN_KEY);
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const statusCode = error?.response?.status;
    const originalRequest = error?.config;

    if (
      statusCode !== 401 ||
      !originalRequest ||
      originalRequest._retry ||
      originalRequest._skipAuthRefresh ||
      isAuthEndpoint(originalRequest.url)
    ) {
      return Promise.reject(error);
    }

    const pathname = typeof window !== "undefined" ? window.location.pathname : "/";
    const onPublicPage = isPublicCustomerPath(pathname);

    try {
      const newAccessToken = await refreshAccessTokenOnce();
      originalRequest._retry = true;
      originalRequest.headers = originalRequest.headers || {};
      originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
      return api(originalRequest);
    } catch (refreshError) {
      const hadAuthHeader = Boolean(originalRequest.headers?.Authorization);
      clearStoredAuth();
      if (typeof authCallbacks.onAuthCleared === "function") {
        authCallbacks.onAuthCleared();
      }

      if (onPublicPage) {
        if (hadAuthHeader && !originalRequest._skipAuthHeader) {
          originalRequest._retry = true;
          originalRequest._skipAuthHeader = true;
          if (originalRequest.headers) {
            delete originalRequest.headers.Authorization;
          }
          return api(originalRequest);
        }
        return Promise.reject(refreshError);
      }

      if (typeof window !== "undefined" && window.location.pathname !== "/login") {
        window.location.assign("/login");
      }
      return Promise.reject(refreshError);
    }
  }
);

export function getApiError(err, fallback = "Something went wrong. Please try again.") {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : null;
          return field ? `${field}: ${item.msg || "Invalid value"}` : item.msg || "Invalid input";
        }
        return String(item);
      })
      .join(" | ");
  }
  if (detail && typeof detail === "object") {
    return detail.msg || detail.message || JSON.stringify(detail);
  }
  return err?.message || fallback;
}
