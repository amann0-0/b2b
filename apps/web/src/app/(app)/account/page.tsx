"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  apiFetch,
  fmtDate,
  type ApiKey,
  type AuditLog,
  type Usage,
  type Webhook,
} from "@/lib/api";
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Input,
  Label,
  Spinner,
  Stat,
  Table,
  Td,
} from "@/components/ui";

export default function AccountPage() {
  const [usage, setUsage] = useState<Usage | null>(null);
  const [keys, setKeys] = useState<ApiKey[] | null>(null);
  const [webhooks, setWebhooks] = useState<Webhook[] | null>(null);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [u, k, w, l] = await Promise.all([
      apiFetch<Usage>("/api/v1/usage"),
      apiFetch<ApiKey[]>("/api/v1/api-keys"),
      apiFetch<Webhook[]>("/api/v1/webhooks"),
      apiFetch<{ items: AuditLog[] }>("/api/v1/audit-logs?page_size=15"),
    ]);
    setUsage(u);
    setKeys(k);
    setWebhooks(w);
    setLogs(l.items);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [u, k, w, l] = await Promise.all([
          apiFetch<Usage>("/api/v1/usage"),
          apiFetch<ApiKey[]>("/api/v1/api-keys"),
          apiFetch<Webhook[]>("/api/v1/webhooks"),
          apiFetch<{ items: AuditLog[] }>("/api/v1/audit-logs?page_size=15"),
        ]);
        if (cancelled) return;
        setUsage(u);
        setKeys(k);
        setWebhooks(w);
        setLogs(l.items);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load account data");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Account</h1>
        <p className="text-sm text-gray-500">Usage, API keys, webhooks and the audit trail</p>
      </div>

      {error && <Alert kind="error">{error}</Alert>}

      {usage && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="Records processed" value={usage.records_processed} />
          <Stat label="AI spend" value={`$${usage.ai_cost_usd.toFixed(2)}`} />
          <Stat label="Exports" value={usage.exports} />
          <Stat label="By type" value={Object.keys(usage.by_type).length} tone="muted" />
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <ApiKeysCard keys={keys} onChanged={() => load().catch(() => {})} />
        <WebhooksCard webhooks={webhooks} onChanged={() => load().catch(() => {})} />
      </div>

      <Card title="Audit trail (recent)">
        {logs.length === 0 ? (
          <EmptyState title="No audit events" />
        ) : (
          <Table headers={["Time", "Actor", "Action", "Resource"]}>
            {logs.map((l) => (
              <tr key={l.id}>
                <Td className="whitespace-nowrap text-xs text-gray-500">{fmtDate(l.created_at)}</Td>
                <Td className="text-xs">{l.actor ?? "system"}</Td>
                <Td className="font-mono text-xs">{l.action}</Td>
                <Td className="text-xs text-gray-500">
                  {l.resource_type ?? "—"} {l.resource_id ? `· ${l.resource_id.slice(0, 8)}` : ""}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  );
}

function ApiKeysCard({ keys, onChanged }: { keys: ApiKey[] | null; onChanged: () => void }) {
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const [newKey, setNewKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function create(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setCreating(true);
    try {
      const created = await apiFetch<{ id: string; key: string; name: string; prefix: string }>(
        "/api/v1/api-keys",
        { method: "POST", body: JSON.stringify({ name }) },
      );
      setNewKey(created.key);
      setName("");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create key");
    } finally {
      setCreating(false);
    }
  }

  async function revoke(id: string) {
    await apiFetch(`/api/v1/api-keys/${id}`, { method: "DELETE" });
    onChanged();
  }

  if (!keys) return <Spinner />;

  return (
    <Card title="API keys">
      <form onSubmit={create} className="mb-4 flex items-end gap-2">
        <div className="flex-1">
          <Label htmlFor="keyName">Key name</Label>
          <Input id="keyName" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <Button type="submit" disabled={creating || !name.trim()}>
          {creating ? "Creating…" : "Create key"}
        </Button>
      </form>
      {error && <div className="mb-3"><Alert kind="error">{error}</Alert></div>}
      {newKey && (
        <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3">
          <p className="text-xs font-semibold text-amber-800">Copy this key now — it is shown once:</p>
          <code className="mt-1 block break-all rounded bg-white px-2 py-1 text-xs text-amber-900">{newKey}</code>
        </div>
      )}
      {keys.length === 0 ? (
        <EmptyState title="No API keys" hint="Keys let clients call the API programmatically." />
      ) : (
        <Table headers={["Name", "Prefix", "Status", "Last used"]}>
          {keys.map((k) => (
            <tr key={k.id}>
              <Td className="font-medium">{k.name}</Td>
              <Td className="font-mono text-xs text-gray-500">{k.prefix}…</Td>
              <Td>
                <span
                  className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${
                    k.is_active
                      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                      : "border-gray-200 bg-gray-100 text-gray-600"
                  }`}
                >
                  {k.is_active ? "ACTIVE" : "REVOKED"}
                </span>
              </Td>
              <Td className="text-xs text-gray-500">{fmtDate(k.last_used_at)}</Td>
              {k.is_active && (
                <Td>
                  <button onClick={() => revoke(k.id)} className="text-xs font-medium text-red-600 hover:text-red-500">
                    Revoke
                  </button>
                </Td>
              )}
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}

const WEBHOOK_EVENTS = [
  "project.created",
  "project.completed",
  "dataset.imported",
  "record.processed",
  "review.decided",
  "export.completed",
];

function WebhooksCard({ webhooks, onChanged }: { webhooks: Webhook[] | null; onChanged: () => void }) {
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [events, setEvents] = useState<string[]>(["project.completed", "review.decided"]);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function create(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setCreating(true);
    try {
      await apiFetch("/api/v1/webhooks", {
        method: "POST",
        body: JSON.stringify({ name, url, events }),
      });
      setName("");
      setUrl("");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create webhook");
    } finally {
      setCreating(false);
    }
  }

  async function remove(id: string) {
    await apiFetch(`/api/v1/webhooks/${id}`, { method: "DELETE" });
    onChanged();
  }

  if (!webhooks) return <Spinner />;

  return (
    <Card title="Webhooks">
      <form onSubmit={create} className="mb-4 space-y-3">
        <div className="flex gap-2">
          <div className="flex-1">
            <Label htmlFor="whName">Name</Label>
            <Input id="whName" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="flex-1">
            <Label htmlFor="whUrl">Endpoint URL</Label>
            <Input id="whUrl" required type="url" placeholder="https://…/receive" value={url} onChange={(e) => setUrl(e.target.value)} />
          </div>
        </div>
        <div>
          <Label>Events</Label>
          <div className="flex flex-wrap gap-1.5">
            {WEBHOOK_EVENTS.map((ev) => {
              const active = events.includes(ev);
              return (
                <button
                  key={ev}
                  type="button"
                  onClick={() => setEvents((cur) => (active ? cur.filter((x) => x !== ev) : [...cur, ev]))}
                  className={`rounded-full border px-2.5 py-1 text-xs font-medium ${
                    active
                      ? "border-indigo-300 bg-indigo-50 text-indigo-700"
                      : "border-gray-200 bg-white text-gray-500 hover:bg-gray-50"
                  }`}
                >
                  {ev}
                </button>
              );
            })}
          </div>
        </div>
        <Button type="submit" disabled={creating || !name.trim() || !url.trim()}>
          {creating ? "Creating…" : "Create webhook"}
        </Button>
      </form>
      {error && <div className="mb-3"><Alert kind="error">{error}</Alert></div>}
      {webhooks.length === 0 ? (
        <EmptyState title="No webhooks" hint="Signed deliveries with retry on failed attempts." />
      ) : (
        <Table headers={["Name", "URL", "Events", ""]}>
          {webhooks.map((w) => (
            <tr key={w.id}>
              <Td className="font-medium">{w.name}</Td>
              <Td className="max-w-40 truncate text-xs text-gray-500">{w.url}</Td>
              <Td className="text-xs text-gray-500">{w.events.length} event{w.events.length === 1 ? "" : "s"}</Td>
              <Td>
                <button onClick={() => remove(w.id)} className="text-xs font-medium text-red-600 hover:text-red-500">
                  Delete
                </button>
              </Td>
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}