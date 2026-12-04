import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { staffApi, STAFF_TOKEN } from "../lib/api";

const AuthCtx = createContext(null);

export const homeFor = (user) =>
  !user ? "/login" : ["admin", "manager"].includes(user.role) ? "/manage" : user.role === "kitchen" ? "/kitchen" : "/waiter";

export function AuthProvider({ children }) {
  const [state, setState] = useState(null);
  const refresh = useCallback(async () => {
    if (!localStorage.getItem(STAFF_TOKEN)) {
      setState(false);
      return;
    }
    try {
      const { data } = await staffApi.get("/auth/me");
      setState(data);
    } catch {
      setState(false);
    }
  }, []);
  useEffect(() => {
    refresh();
  }, [refresh]);
  const login = async (email, password) => {
    const { data } = await staffApi.post("/auth/login", { email, password });
    localStorage.setItem(STAFF_TOKEN, data.token);
    setState({ user: data.user, restaurant: data.restaurant });
    return data.user;
  };
  const logout = () => {
    localStorage.removeItem(STAFF_TOKEN);
    setState(false);
  };
  const can = (...perms) => !!state && perms.some((p) => state.user.perms.includes(p));
  return (
    <AuthCtx.Provider value={{ auth: state, user: state ? state.user : null, restaurant: state ? state.restaurant : null, login, logout, can }}>
      {children}
    </AuthCtx.Provider>
  );
}

export const useAuth = () => useContext(AuthCtx);

export function RequireStaff({ perms, children }) {
  const { auth, can, user } = useAuth();
  if (auth === null)
    return <div className="p-10 text-center text-stone-500" data-testid="auth-loading">Loading…</div>;
  if (auth === false) return <Navigate to="/login" replace />;
  if (perms && !can(...perms)) return <Navigate to={homeFor(user)} replace />;
  return children;
}
