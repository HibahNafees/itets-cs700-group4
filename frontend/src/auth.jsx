import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, setUnauthorizedHandler } from './api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expired, setExpired] = useState(false);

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
    setUser(null);
  }, []);

  const value = useMemo(() => {
    const role = user?.role;
    return {
      user, loading, expired, login, logout,
      canEdit: role === 'admin' || role === 'staff',
      isAdmin: role === 'admin',
    };
  }, [user, loading, expired, login, logout]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
