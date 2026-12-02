import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { api, setCsrfToken, setUnauthorizedHandler } from './api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState('');
  const idleMinutes = useRef(15);
  const lastActivity = useRef(Date.now());

  const clearLocal = useCallback((message) => {
    setCsrfToken(null);
    setUser(null);
    if (message) setNotice(message);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler((msg) => clearLocal(msg || 'Please sign in again.'));
    api('/auth/me')
      .then((d) => {
        if (d.user) {
          setCsrfToken(d.csrf_token);
          idleMinutes.current = d.idle_timeout_minutes || 15;
          setUser(d.user);
        } else if (d.session_expired) {
          setNotice('Your session expired due to inactivity. Please sign in again.');
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [clearLocal]);

  useEffect(() => {
    if (!user) return undefined;
    const bump = () => { lastActivity.current = Date.now(); };
    const events = ['mousemove', 'keydown', 'click', 'scroll', 'touchstart'];
    events.forEach((e) => window.addEventListener(e, bump, { passive: true }));
    const timer = setInterval(() => {
      if (Date.now() - lastActivity.current > idleMinutes.current * 60 * 1000) {
        api('/auth/logout', { method: 'POST' }).catch(() => {});
        clearLocal('You were signed out after a period of inactivity to protect your information.');
      }
    }, 20000);
    return () => {
      events.forEach((e) => window.removeEventListener(e, bump));
      clearInterval(timer);
    };
  }, [user, clearLocal]);

  const login = async (email, password) => {
    const d = await api('/auth/login', { method: 'POST', body: { email, password } });
    setCsrfToken(d.csrf_token);
    lastActivity.current = Date.now();
    setNotice('');
    setUser(d.user);
    return d.user;
  };

  const logout = async () => {
    try {
      await api('/auth/logout', { method: 'POST' });
    } finally {
      clearLocal('You have been signed out.');
    }
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, notice, setNotice }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}

export function homeFor(user) {
  if (!user) return '/login';
  return { student: '/my-cases', staff: '/queue', admin: '/admin' }[user.role] || '/login';
}
