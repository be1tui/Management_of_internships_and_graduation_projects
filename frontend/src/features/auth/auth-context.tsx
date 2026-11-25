import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  getAccessToken,
  registerUnauthorizedHandler,
  setAccessToken,
} from '../../lib/api-client';
import { getDefaultPathForRole } from '../../lib/permissions';
import { queryClient } from '../../lib/query-client';
import type { MePayload, UserRole } from '../../types';
import { authApi } from './api';

interface AuthContextValue {
  me: MePayload | null;
  activeRole: UserRole | null;
  sessionRevision: number;
  isAuthenticated: boolean;
  isLoading: boolean;
  theme: 'LIGHT' | 'DARK' | 'SYSTEM';
  login: (identifier: string, password: string) => Promise<{ me: MePayload; needsRoleSelection: boolean; defaultPath: string }>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
  switchRole: (role: UserRole) => void;
  refreshMe: () => Promise<MePayload | null>;
  applyTheme: (theme: 'LIGHT' | 'DARK' | 'SYSTEM') => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function syncDocumentDarkClass(theme: 'LIGHT' | 'DARK' | 'SYSTEM') {
  const prefersDark =
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-color-scheme: dark)').matches;
  const shouldDark = theme === 'DARK' || (theme === 'SYSTEM' && prefersDark);
  document.documentElement.classList.toggle('dark', shouldDark);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<MePayload | null>(null);
  const [activeRole, setActiveRole] = useState<UserRole | null>(null);
  const [sessionRevision, setSessionRevision] = useState(0);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [theme, setTheme] = useState<'LIGHT' | 'DARK' | 'SYSTEM'>('LIGHT');

  const applyTheme = useCallback((next: 'LIGHT' | 'DARK' | 'SYSTEM') => {
    setTheme(next);
    syncDocumentDarkClass(next);
  }, []);

  useEffect(() => {
    syncDocumentDarkClass(theme);
  }, [theme]);

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      setAccessToken(null);
      setMe(null);
      setActiveRole(null);
      if (typeof sessionStorage !== 'undefined') {
        sessionStorage.removeItem('active_role_code');
      }
      queryClient.clear();
    });
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function bootstrapSession() {
      try {
        const tokens = await authApi.refresh();
        if (cancelled) return;
        setAccessToken(tokens.access_token);
        const payload = await authApi.getMe();
        if (cancelled) return;
        setMe(payload);
        if (payload.settings?.theme) {
          applyTheme(payload.settings.theme);
        }
        const availableRoles = payload.roles.map((r) => r.role_code);
        const savedRole =
          typeof sessionStorage !== 'undefined'
            ? (sessionStorage.getItem('active_role_code') as UserRole | null)
            : null;
        setActiveRole(
          savedRole && availableRoles.includes(savedRole) ? savedRole : (availableRoles[0] ?? null),
        );
      } catch {
        if (!cancelled) {
          setAccessToken(null);
          setMe(null);
          setActiveRole(null);
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }
    void bootstrapSession();
    return () => {
      cancelled = true;
    };
  }, [applyTheme]);

  const refreshMe = useCallback(async () => {
    if (!getAccessToken()) return null;
    try {
      const payload = await authApi.getMe();
      setMe(payload);
      if (payload.settings?.theme) {
        applyTheme(payload.settings.theme);
      }
      const availableRoles = payload.roles.map((r) => r.role_code);
      setActiveRole((prev) => (prev && availableRoles.includes(prev) ? prev : availableRoles[0] ?? null));
      return payload;
    } catch {
      setMe(null);
      setActiveRole(null);
      return null;
    }
  }, [applyTheme]);

  const login = useCallback(
    async (identifier: string, password: string) => {
      const tokens = await authApi.login({ identifier, password });
      setAccessToken(tokens.access_token);
      const payload = await authApi.getMe();
      queryClient.removeQueries({ queryKey: ['similarity'] });
      setSessionRevision((revision) => revision + 1);
      setMe(payload);
      if (payload.settings?.theme) {
        applyTheme(payload.settings.theme);
      }
      const roles = payload.roles.map((r) => r.role_code);
      const firstRole = roles[0] ?? 'STUDENT';
      setActiveRole(firstRole);
      if (typeof sessionStorage !== 'undefined') {
        sessionStorage.setItem('active_role_code', firstRole);
      }
      return {
        me: payload,
        needsRoleSelection: roles.length > 1,
        defaultPath: getDefaultPathForRole(firstRole),
      };
    },
    [applyTheme],
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // ignore
    } finally {
      setAccessToken(null);
      setMe(null);
      setActiveRole(null);
      if (typeof sessionStorage !== 'undefined') {
        sessionStorage.removeItem('active_role_code');
      }
      queryClient.clear();
    }
  }, []);

  const logoutAll = useCallback(async () => {
    try {
      await authApi.logoutAll();
    } finally {
      setAccessToken(null);
      setMe(null);
      setActiveRole(null);
      if (typeof sessionStorage !== 'undefined') {
        sessionStorage.removeItem('active_role_code');
      }
      queryClient.clear();
    }
  }, []);

  const switchRole = useCallback(
    (role: UserRole) => {
      if (!me) return;
      const allowed = me.roles.some((r) => r.role_code === role);
      if (allowed) {
        if (role !== activeRole) {
          void queryClient.cancelQueries({ queryKey: ['similarity'] });
          queryClient.removeQueries({ queryKey: ['similarity'] });
        }
        setActiveRole(role);
        if (typeof sessionStorage !== 'undefined') {
          sessionStorage.setItem('active_role_code', role);
        }
      }
    },
    [me, activeRole],
  );

  return (
    <AuthContext.Provider
      value={{
        me,
        activeRole,
        sessionRevision,
        isAuthenticated: Boolean(me && getAccessToken()),
        isLoading,
        theme,
        login,
        logout,
        logoutAll,
        switchRole,
        refreshMe,
        applyTheme,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
