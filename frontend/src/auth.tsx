import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { Link, Navigate } from 'react-router-dom';
export interface User { id: string; email: string; name: string; role: string; verified: boolean; active: boolean; password_enabled: boolean; permissions: string[] }
let csrfToken = '';
export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  if (method !== 'GET' && !csrfToken) { const response = await fetch('/api/auth/csrf', { credentials: 'include' }); if (!response.ok) throw new Error('Unable to initialize secure session. Please try again.'); csrfToken = (await response.json()).token; }
  const response = await fetch(`/api${path}`, { method, credentials: 'include', headers: { 'Content-Type': 'application/json', ...(method !== 'GET' ? {'X-CSRF-Token': csrfToken} : {}) }, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
  if (!response.ok) { const error = await response.json().catch(() => ({})); throw new Error(typeof error.detail === 'string' ? error.detail : 'Please check your entries and try again.'); }
  if (['/auth/login', '/auth/logout', '/auth/change-password'].includes(path)) csrfToken = '';
  return response.json();
}
type Auth = { user: User | null; loading: boolean; error: string; refresh: () => Promise<void>; login: (email: string, password: string) => Promise<void>; logout: () => Promise<void>; brand: string; redirect: string; ssoEnabled: boolean; ssoAccountUrl: string };
const Context = createContext<Auth | null>(null);
export function AuthProvider({children}: {children: ReactNode}) {
  const [user, setUser] = useState<User | null>(null), [loading, setLoading] = useState(true), [error, setError] = useState('');
  const [config, setConfig] = useState({brand: 'AuthForge', loginRedirect: '/dashboard', ssoEnabled: false, ssoAccountUrl: ''});
  async function refresh() { const response = await fetch('/api/auth/me', {credentials: 'include'}); if (response.status === 401) setUser(null); else if (!response.ok) throw new Error('Account service is unavailable.'); else setUser(await response.json()); }
  useEffect(() => { Promise.all([refresh(), api<typeof config>('/config').then(setConfig)]).catch((e: Error) => setError(e.message)).finally(() => setLoading(false)); }, []);
  return <Context.Provider value={{user, loading, error, refresh, brand: config.brand, redirect: config.loginRedirect, ssoEnabled:config.ssoEnabled, ssoAccountUrl:config.ssoAccountUrl, login: async (email, password) => {setUser(await api<User>('/auth/login', 'POST', {email, password}));}, logout: async () => {await api('/auth/logout', 'POST'); setUser(null);}}}>{children}</Context.Provider>;
}
export function useAuth() { const value = useContext(Context); if (!value) throw new Error('AuthProvider is required'); return value; }
export function ProtectedRoute({children, permission, verified = false}: {children: ReactNode; permission?: string; verified?: boolean}) { const {user, loading, error} = useAuth(); if (loading) return <p className="loading">Loading your account…</p>; if (error) return <p role="alert" className="loading">{error}</p>; if (!user) return <Navigate to="/login" replace/>; if (permission && !user.permissions.includes(permission)) return <p className="loading">You do not have access to this page.</p>; if (verified && !user.verified) return <div className="loading"><p>Verify your email before accessing member management.</p><Link to="/account">Go to My account to resend verification</Link></div>; return children; }
