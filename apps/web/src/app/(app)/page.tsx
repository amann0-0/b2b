"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  apiFetch,
  fmtDate,
  type Job,
  type Project,
  type Review,
  type Usage,
} from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { Badge, Card, EmptyState, Spinner, Stat, Table, Td } from "@/components/ui";

export default function DashboardPage() {
  const { org } = useAuth();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [proj, u] = await Promise.all([
          apiFetch<Project[]>("/api/v1/projects"),
          apiFetch<Usage>("/api/v1/usage").catch(() => null),
        ]);
        if (cancelled) return;
        setProjects(proj);
        setUsage(u);
        const projectId = proj[0]?.id;
        const [j, r] = await Promise.all([
          apiFetch<Job[]>(`/api/v1/jobs?limit=5`).catch(() => []),
          projectId
            ? apiFetch<Review[]>(`/api/v1/reviews?project_id=${projectId}&status=PENDING&page_size=5`).catch(() => [])
            : Promise.resolve([] as Review[]),
        ]);
        if (!cancelled) {
          setJobs(j);
          setReviews(r);
        }
      } catch {
        // individual calls already fall back; ignore
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (!projects) return <Spinner />;

  const pendingReviews = reviews.filter((r) => r.status === "PENDING").length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Dashboard</h1>
        <p className="text-sm text-gray-500">
          {org ? `${org.name} workspace` : "Workspace"} overview
        </p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Projects" value={projects.length} />
        <Stat label="Records processed" value={usage?.records_processed ?? "—"} />
        <Stat label="Pending reviews" value={pendingReviews} tone={pendingReviews > 0 ? "warn" : "default"} />
        <Stat label="Exports created" value={usage?.exports ?? "—"} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Projects" actions={
          <Link href="/projects" className="text-xs font-medium text-indigo-600 hover:text-indigo-500">
            View all →
          </Link>
        }>
          {projects.length === 0 ? (
            <EmptyState
              title="No projects yet"
              hint="Create a project to start qualifying datasets."
            />
          ) : (
            <ul className="space-y-2">
              {projects.map((p) => (
                <li key={p.id}>
                  <Link
                    href={`/projects/${p.id}`}
                    className="flex items-center justify-between rounded-md border border-gray-200 px-3 py-2 hover:border-indigo-300 hover:bg-indigo-50/40"
                  >
                    <span className="text-sm font-medium text-gray-900">{p.name}</span>
                    <span className="flex items-center gap-2">
                      <span className="text-xs text-gray-500">{fmtDate(p.updated_at)}</span>
                      <Badge tone={p.status}>{p.status}</Badge>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Recent jobs">
          {jobs.length === 0 ? (
            <EmptyState title="No jobs yet" hint="Processing jobs appear here after you upload data." />
          ) : (
            <Table headers={["Type", "Status", "Progress", "Started"]}>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <Td>{j.job_type}</Td>
                  <Td>
                    <Badge tone={j.status}>{j.status}</Badge>
                  </Td>
                  <Td>
                    {j.progress_percent.toFixed(0)}% · {j.processed_rows}/{j.total_rows}
                  </Td>
                  <Td className="text-xs text-gray-500">{fmtDate(j.created_at)}</Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      </div>

      <Card title="Review queue">
        {reviews.length === 0 ? (
          <EmptyState title="Nothing waiting for review" hint="Records flagged REVIEW_REQUIRED appear here." />
        ) : (
          <Table headers={["Record", "Original decision", "Created", ""]}>
            {reviews.map((r) => (
              <tr key={r.id}>
                <Td>
                  {String(r.record?.original_data?.company_name ?? r.record?.original_data?.email ?? r.record_id)}
                </Td>
                <Td>
                  <Badge tone={r.original_decision}>{r.original_decision}</Badge>
                </Td>
                <Td className="text-xs text-gray-500">{fmtDate(r.created_at)}</Td>
                <Td>
                  <Link href="/review" className="text-xs font-medium text-indigo-600 hover:text-indigo-500">
                    Review →
                  </Link>
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  );
}