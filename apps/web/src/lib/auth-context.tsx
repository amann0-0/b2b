"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useRouter } from "next/navigation";
import {
  apiFetch,
  setOrgId,
  type Organization,
  type User,
} from "@/lib/api";

interface AuthState {
  user: User | null;
  organizations: Organization[];
  org: Organization | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string, orgName: string) => Promise<void>;
  logout: () => Promise<void>;
  selectOrg: (orgId: string) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [org, setOrg] = useState<Organization | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const [me, orgs] = await Promise.all([
        apiFetch<User>("/api/v1/auth/me"),
        apiFetch<Organization[]>("/api/v1/auth/organizations"),
      ]);
      setUser(me);
      setOrganizations(orgs);
      const stored = typeof window !== "undefined" ? window.localStorage.getItem("dq_org_id") : null;
      const active = orgs.find((o) => o.id === stored) ?? orgs[0] ?? null;
      setOrg(active);
      setOrgId(active?.id ?? null);
    } catch {
      setUser(null);
      setOrganizations([]);
      setOrg(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const login = useCallback(
    async (email: string, password: string) => {
      await apiFetch("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      await refresh();
      router.push("/");
    },
    [refresh, router],
  );

  const register = useCallback(
    async (email: string, password: string, fullName: string, orgName: string) => {
      await apiFetch("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password, full_name: fullName, organization_name: orgName }),
      });
      await refresh();
      router.push("/");
    },
    [refresh, router],
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // session may already be gone
    }
    setUser(null);
    setOrganizations([]);
    setOrg(null);
    setOrgId(null);
    router.push("/login");
  }, [router]);

  const selectOrg = useCallback(
    (orgId: string) => {
      const next = organizations.find((o) => o.id === orgId) ?? null;
      setOrg(next);
      setOrgId(next?.id ?? null);
      router.refresh();
    },
    [organizations, router],
  );

  return (
    <AuthContext.Provider
      value={{ user, organizations, org, loading, login, register, logout, selectOrg }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}