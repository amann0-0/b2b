"use client";

import { type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { cn } from "@/components/ui";

const NAV = [
  { href: "/", label: "Dashboard", icon: "◧" },
  { href: "/projects", label: "Projects", icon: "▤" },
  { href: "/review", label: "Review queue", icon: "⚑" },
  { href: "/exports", label: "Exports", icon: "⇩" },
  { href: "/account", label: "Account", icon: "⚙" },
];

export function Shell({ children }: { children: ReactNode }) {
  const { user, organizations, org, logout, selectOrg } = useAuth();
  const pathname = usePathname();

  return (
    <div className="flex min-h-screen bg-gray-50">
      <aside className="flex w-60 flex-col border-r border-gray-200 bg-white">
        <div className="border-b border-gray-200 px-4 py-4">
          <div className="text-sm font-semibold text-gray-900">DataQualify</div>
          <div className="text-xs text-gray-500">Qualification platform</div>
        </div>
        <nav className="flex-1 space-y-1 px-3 py-4">
          {NAV.map((item) => {
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium",
                  active ? "bg-indigo-50 text-indigo-700" : "text-gray-600 hover:bg-gray-100",
                )}
              >
                <span aria-hidden>{item.icon}</span>
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-gray-200 px-4 py-4">
          {organizations.length > 1 && (
            <select
              className="mb-3 w-full rounded-md border border-gray-300 px-2 py-1.5 text-xs text-gray-700"
              value={org?.id ?? ""}
              onChange={(e) => selectOrg(e.target.value)}
            >
              {organizations.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          )}
          <div className="mb-2 truncate text-xs font-medium text-gray-800">
            {user?.full_name || user?.email}
          </div>
          <div className="mb-3 truncate text-xs text-gray-500">
            {org?.name} · {org?.role}
          </div>
          <button
            onClick={() => logout()}
            className="text-xs font-medium text-gray-500 hover:text-red-600"
          >
            Sign out
          </button>
        </div>
      </aside>
      <main className="flex-1 px-8 py-6">{children}</main>
    </div>
  );
}