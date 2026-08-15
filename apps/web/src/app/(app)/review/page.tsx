"use client";

import { useCallback, useEffect, useState } from "react";
import {
  apiFetch,
  fmtDate,
  type Project,
  type Review,
} from "@/lib/api";
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  JsonBlock,
  Select,
  Spinner,
  Table,
  Td,
  Textarea,
} from "@/components/ui";

export default function ReviewPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [reviews, setReviews] = useState<Review[] | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadReviews = useCallback(async () => {
    if (!projectId) return;
    const params = new URLSearchParams({ project_id: projectId, status: "PENDING", page_size: "100" });
    const data = await apiFetch<{ items: Review[]; total: number }>(`/api/v1/reviews?${params}`);
    setReviews(data.items);
    setExpanded(null);
  }, [projectId]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const p = await apiFetch<Project[]>("/api/v1/projects");
        if (!cancelled) setProjects(p);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load projects");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!projectId) {
      setReviews(null);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const params = new URLSearchParams({ project_id: projectId, status: "PENDING", page_size: "100" });
        const data = await apiFetch<{ items: Review[]; total: number }>(`/api/v1/reviews?${params}`);
        if (cancelled) return;
        setReviews(data.items);
        setExpanded(null);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load reviews");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  async function decide(review: Review, action: "approve" | "reject" | "escalate") {
    setBusy(review.id);
    setError(null);
    try {
      await apiFetch(`/api/v1/reviews/${review.id}/decide`, {
        method: "POST",
        body: JSON.stringify({ action, note: notes[review.id] ?? "" }),
      });
      await loadReviews();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit decision");
    } finally {
      setBusy(null);
    }
  }

  const pending = (reviews ?? []).length;

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Review queue</h1>
          <p className="text-sm text-gray-500">
            {pending > 0 ? `${pending} record${pending === 1 ? "" : "s"} waiting for a human decision` : "No pending reviews"}
          </p>
        </div>
        <Select className="!w-64" value={projectId} onChange={(e) => setProjectId(e.target.value)}>
          <option value="">Select a project…</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
      </div>

      {error && <Alert kind="error">{error}</Alert>}

      {!projectId ? (
        <EmptyState title="Choose a project" hint="Pending reviews are listed per project." />
      ) : reviews === null ? (
        <Spinner />
      ) : reviews.length === 0 ? (
        <EmptyState title="Queue is clear" hint="No pending reviews for this project." />
      ) : (
        <Card title={`Pending (${reviews.length})`}>
          <Table headers={["Company / Email", "Original decision", "Confidence", "Reason", "Created", "Decision"]}>
            {reviews.map((r) => {
              const data = r.record?.original_data ?? {};
              const company = String(data.company_name ?? data.email ?? r.record_id);
              return (
                <>
                  <tr key={r.id} className="cursor-pointer hover:bg-gray-50" onClick={() => setExpanded(expanded === r.id ? null : r.id)}>
                    <Td className="font-medium">{company}</Td>
                    <Td>
                      <Badge tone={r.original_decision}>{r.original_decision}</Badge>
                    </Td>
                    <Td>{r.record?.confidence != null ? `${(r.record.confidence * 100).toFixed(0)}%` : "—"}</Td>
                    <Td className="max-w-xs truncate text-xs text-gray-500">{r.record?.decision_reason ?? "—"}</Td>
                    <Td className="text-xs text-gray-500">{fmtDate(r.created_at)}</Td>
                    <Td className="text-xs text-indigo-600">{expanded === r.id ? "▾ hide" : "▸ review"}</Td>
                  </tr>
                  {expanded === r.id && (
                    <tr className="bg-gray-50">
                      <Td colSpan={6}>
                        <div className="space-y-3">
                          <JsonBlock data={r.record?.evidence ?? {}} />
                          <div className="flex flex-wrap items-center gap-2">
                            <Textarea
                              rows={2}
                              placeholder="Optional note for the audit trail…"
                              className="!w-96"
                              value={notes[r.id] ?? ""}
                              onChange={(e) => setNotes((n) => ({ ...n, [r.id]: e.target.value }))}
                            />
                            <Button
                              variant="secondary"
                              onClick={() => decide(r, "approve")}
                              disabled={busy === r.id}
                            >
                              ✓ Approve
                            </Button>
                            <Button
                              variant="danger"
                              onClick={() => decide(r, "reject")}
                              disabled={busy === r.id}
                            >
                              ✗ Reject
                            </Button>
                            <Button
                              variant="secondary"
                              onClick={() => decide(r, "escalate")}
                              disabled={busy === r.id}
                            >
                              ▲ Escalate
                            </Button>
                          </div>
                        </div>
                      </Td>
                    </tr>
                  )}
                </>
              );
            })}
          </Table>
        </Card>
      )}
    </div>
  );
}