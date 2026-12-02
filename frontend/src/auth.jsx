import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, setUnauthorizedHandler } from './api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expired, setExpired] = useState(false);
  // true after an explicit sign-out, so the route guard does not remember the old page for the next user (T-172)
  const [signedOut, setSignedOut] = useState(false);

  useEffect(() => {
    setUnauthorizedHandler((code) => {
      setUser(null);
      if (code === 'session_expired') setExpired(true);
    });
    api('/api/me')
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (username, password) => {
    const u = await api('/api/login', { method: 'POST', body: { username, password } });
    setExpired(false);
    setSignedOut(false);
    setUser(u);
    return u;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api('/api/logout', { method: 'POST' });
    } catch {
      /* already signed out */
    }
    setExpired(false);
    setSignedOut(true);
    setUser(null);
  }, []);

  const value = useMemo(() => {
    const role = user?.role;
    return {
      user, loading, expired, signedOut, login, logout,
      canEdit: role === 'admin' || role === 'staff',
      isAdmin: role === 'admin',
    };
  }, [user, loading, expired, signedOut, login, logout]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
