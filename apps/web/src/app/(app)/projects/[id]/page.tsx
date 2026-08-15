"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  apiFetch,
  fmtBytes,
  fmtDate,
  type Dataset,
  type DecisionSummary,
  type Job,
  type Project,
  type RecordItem,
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

type Tab = "datasets" | "records" | "rules";

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [project, setProject] = useState<Project | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [tab, setTab] = useState<Tab>("datasets");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [p, d] = await Promise.all([
      apiFetch<Project>(`/api/v1/projects/${id}`),
      apiFetch<Dataset[]>(`/api/v1/datasets?project_id=${id}`),
    ]);
    setProject(p);
    setDatasets(d);
  }, [id]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [p, d] = await Promise.all([
          apiFetch<Project>(`/api/v1/projects/${id}`),
          apiFetch<Dataset[]>(`/api/v1/datasets?project_id=${id}`),
        ]);
        if (cancelled) return;
        setProject(p);
        setDatasets(d);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load project");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id]);

  if (!project) return <Spinner />;

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <Link href="/projects" className="text-xs font-medium text-indigo-600 hover:text-indigo-500">
            ← Projects
          </Link>
          <h1 className="mt-1 text-xl font-semibold text-gray-900">{project.name}</h1>
          <p className="text-sm text-gray-500">
            {project.project_type} · {project.client_name ? `Client: ${project.client_name}` : "No client"} · Updated{" "}
            {fmtDate(project.updated_at)}
          </p>
        </div>
        <Badge tone={project.status}>{project.status}</Badge>
      </div>

      {error && <Alert kind="error">{error}</Alert>}
      {notice && <Alert kind="success">{notice}</Alert>}

      <div className="flex gap-1 border-b border-gray-200">
        {(["datasets", "records", "rules"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`-mb-px rounded-t-md border-b-2 px-4 py-2 text-sm font-medium capitalize ${
              tab === t
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-gray-500 hover:text-gray-800"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "datasets" && (
        <DatasetsTab
          project={project}
          datasets={datasets}
          onChanged={() => {
            load();
            setNotice("Dataset uploaded.");
            setTimeout(() => setNotice(null), 4000);
          }}
        />
      )}
      {tab === "records" && <RecordsTab datasets={datasets} />}
      {tab === "rules" && (
        <RulesTab
          project={project}
          onSaved={(p) => {
            setProject(p);
            setNotice("Rules updated.");
            setTimeout(() => setNotice(null), 4000);
          }}
        />
      )}
    </div>
  );
}

function DatasetsTab({
  project,
  datasets,
  onChanged,
}: {
  project: Project;
  datasets: Dataset[];
  onChanged: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [processingId, setProcessingId] = useState<string | null>(null);
  const [processError, setProcessError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  async function upload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setProcessError(null);
    try {
      const form = new FormData();
      form.append("project_id", project.id);
      form.append("name", file.name);
      form.append("file", file);
      await apiFetch("/api/v1/datasets/upload", { method: "POST", body: form }, 300000);
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      onChanged();
    } catch (err) {
      setProcessError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function process(datasetId: string) {
    setProcessingId(datasetId);
    setProcessError(null);
    try {
      await apiFetch<Job>("/api/v1/jobs", {
        method: "POST",
        body: JSON.stringify({ dataset_id: datasetId }),
      });
      await waitForJob(datasetId);
    } catch (err) {
      setProcessError(err instanceof Error ? err.message : "Processing failed");
    } finally {
      setProcessingId(null);
      onChanged();
    }
  }

  async function waitForJob(datasetId: string) {
    for (let i = 0; i < 240; i++) {
      const jobs = await apiFetch<Job[]>(`/api/v1/jobs?dataset_id=${datasetId}`);
      const job = jobs.find((j) => j.job_type === "PROCESS");
      if (!job) break;
      if (job.status === "COMPLETED" || job.status === "FAILED" || job.status === "CANCELLED") return;
      await new Promise((r) => setTimeout(r, 1000));
    }
  }

  return (
    <div className="space-y-6">
      <Card title="Upload dataset">
        <form onSubmit={upload} className="flex flex-wrap items-end gap-3">
          <div className="min-w-64 flex-1">
            <input
              ref={inputRef}
              type="file"
              accept=".csv,.tsv,.json,.jsonl,.xlsx,.xls,.txt"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm text-gray-600 file:mr-3 file:rounded-md file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-indigo-700 hover:file:bg-indigo-100"
            />
            <p className="mt-1 text-xs text-gray-500">
              CSV, TSV, JSON, JSONL, XLSX or TXT · uploads are auto-imported.
            </p>
          </div>
          <Button type="submit" disabled={!file || uploading}>
            {uploading ? "Uploading…" : "Upload"}
          </Button>
        </form>
        {processError && <div className="mt-3"><Alert kind="error">{processError}</Alert></div>}
      </Card>

      {datasets.length === 0 ? (
        <EmptyState title="No datasets" hint="Upload a file above to get started." />
      ) : (
        <Card title={`Datasets (${datasets.length})`}>
          <Table headers={["Name", "Format", "Rows", "Size", "Status", "Processed", ""]}>
            {datasets.map((d) => (
              <tr key={d.id}>
                <Td className="font-medium">{d.name}</Td>
                <Td className="text-xs text-gray-500">{d.file_format.toUpperCase()}</Td>
                <Td>{d.row_count}</Td>
                <Td className="text-xs text-gray-500">{fmtBytes(d.size_bytes)}</Td>
                <Td>
                  <Badge tone={d.status}>{d.status}</Badge>
                  {d.error_message && (
                    <div className="mt-1 text-xs text-red-600">{d.error_message}</div>
                  )}
                </Td>
                <Td>
                  <DatasetSummary datasetId={d.id} />
                </Td>
                <Td>
                  <Button
                    variant="secondary"
                    className="!px-2.5 !py-1 text-xs"
                    disabled={processingId === d.id || d.status === "PROCESSING"}
                    onClick={() => process(d.id)}
                  >
                    {processingId === d.id ? "Processing…" : "Process"}
                  </Button>
                </Td>
              </tr>
            ))}
          </Table>
        </Card>
      )}
    </div>
  );
}

function DatasetSummary({ datasetId }: { datasetId: string }) {
  const [summary, setSummary] = useState<DecisionSummary | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiFetch<DecisionSummary>(`/api/v1/records/summary?dataset_id=${datasetId}`)
      .then((s) => {
        if (!cancelled) setSummary(s);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [datasetId]);

  if (!summary || summary.processed === 0) return <span className="text-xs text-gray-400">—</span>;
  return (
    <div className="flex gap-2 text-xs">
      <span className="text-emerald-600">✓ {summary.qualified}</span>
      <span className="text-red-600">✗ {summary.rejected}</span>
      <span className="text-amber-600">? {summary.review}</span>
      <span className="text-gray-400">{summary.error} err</span>
    </div>
  );
}

function RecordsTab({ datasets }: { datasets: Dataset[] }) {
  const [datasetId, setDatasetId] = useState<string>("");
  const [records, setRecords] = useState<RecordItem[]>([]);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (datasets.length > 0 && !datasetId) setDatasetId(datasets[0].id);
  }, [datasets, datasetId]);

  useEffect(() => {
    if (!datasetId) return;
    let cancelled = false;
    setLoading(true);
    (async () => {
      try {
        const params = new URLSearchParams({ dataset_id: datasetId, page: String(page), page_size: "50" });
        if (filter) params.set("decision", filter);
        const r = await apiFetch<{ items: RecordItem[]; total: number }>(`/api/v1/records?${params}`);
        if (cancelled) return;
        setRecords(r.items);
        setTotal(r.total);
      } catch {
        // keep previous rows on failure
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [datasetId, filter, page]);

  return (
    <Card
      title="Records"
      actions={
        <div className="flex items-center gap-2">
          <Select
            className="!w-56"
            value={datasetId}
            onChange={(e) => {
              setDatasetId(e.target.value);
              setPage(1);
            }}
          >
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </Select>
          <Select
            className="!w-40"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All decisions</option>
            <option value="QUALIFIED">Qualified</option>
            <option value="REJECTED">Rejected</option>
            <option value="REVIEW_REQUIRED">Review required</option>
            <option value="PENDING">Pending</option>
          </Select>
        </div>
      }
    >
      {loading ? (
        <Spinner />
      ) : records.length === 0 ? (
        <EmptyState title="No records" hint="Process a dataset to see decisions here." />
      ) : (
        <>
          <p className="mb-2 text-xs text-gray-500">
            {total} record{total === 1 ? "" : "s"} · processing from this dataset
          </p>
          <Table headers={["#", "Company / Email", "Decision", "Confidence", "Reason", ""]}>
            {records.map((r) => (
              <Row key={r.id} record={r} expanded={expanded === r.id} onToggle={() => setExpanded(expanded === r.id ? null : r.id)} />
            ))}
          </Table>
          <div className="mt-3 flex items-center justify-between text-xs text-gray-500">
            <span>
              Page {page} · {total} total
            </span>
            <div className="flex gap-2">
              <Button variant="secondary" className="!px-2.5 !py-1 text-xs" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                ← Prev
              </Button>
              <Button variant="secondary" className="!px-2.5 !py-1 text-xs" disabled={page * 50 >= total} onClick={() => setPage(page + 1)}>
                Next →
              </Button>
            </div>
          </div>
        </>
      )}
    </Card>
  );
}

function Row({
  record,
  expanded,
  onToggle,
}: {
  record: RecordItem;
  expanded: boolean;
  onToggle: () => void;
}) {
  const company = String(record.original_data.company_name ?? record.original_data.email ?? record.id);
  return (
    <>
      <tr className="cursor-pointer hover:bg-gray-50" onClick={onToggle}>
        <Td className="text-xs text-gray-400">{record.row_number}</Td>
        <Td className="max-w-xs truncate font-medium">{company}</Td>
        <Td>
          {record.decision ? (
            <Badge tone={record.decision}>{record.decision}</Badge>
          ) : (
            <Badge tone={record.status}>{record.status}</Badge>
          )}
        </Td>
        <Td>{record.confidence != null ? `${(record.confidence * 100).toFixed(0)}%` : "—"}</Td>
        <Td className="max-w-md truncate text-xs text-gray-500">{record.decision_reason ?? "—"}</Td>
        <Td className="text-xs text-indigo-600">{expanded ? "▾ hide" : "▸ details"}</Td>
      </tr>
      {expanded && (
        <tr className="bg-gray-50">
          <Td colSpan={6}>
            <div className="grid gap-4 lg:grid-cols-2">
              <div>
                <div className="mb-1 text-xs font-semibold uppercase text-gray-500">Original data</div>
                <JsonBlock data={record.original_data} />
              </div>
              <div>
                <div className="mb-1 text-xs font-semibold uppercase text-gray-500">Evidence</div>
                <JsonBlock data={record.evidence ?? {}} />
              </div>
            </div>
            {record.failed_rules && record.failed_rules.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1">
                {record.failed_rules.map((r) => (
                  <span key={r} className="rounded bg-red-50 px-2 py-0.5 text-xs font-medium text-red-700">
                    {r}
                  </span>
                ))}
              </div>
            )}
            {record.duplicate_reason && (
              <p className="mt-2 text-xs text-gray-600">Duplicate: {record.duplicate_reason}</p>
            )}
          </Td>
        </tr>
      )}
    </>
  );
}

function RulesTab({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const [rules, setRules] = useState(JSON.stringify(project.processing_rules, null, 2));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    setSaving(true);
    try {
      const parsed = JSON.parse(rules);
      const updated = await apiFetch<Project>(`/api/v1/projects/${project.id}`, {
        method: "PATCH",
        body: JSON.stringify({ processing_rules: parsed }),
      });
      onSaved(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save rules");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title="Processing rules (JSON)">
        <Textarea rows={26} value={rules} onChange={(e) => setRules(e.target.value)} spellCheck={false} />
        {error && <div className="mt-3"><Alert kind="error">{error}</Alert></div>}
        <div className="mt-3 flex justify-end">
          <Button onClick={save} disabled={saving}>
            {saving ? "Saving…" : "Save rules"}
          </Button>
        </div>
      </Card>
      <div className="space-y-4">
        <Card title="Rule reference">
          <dl className="space-y-3 text-sm">
            <div>
              <dt className="font-medium text-gray-900">exclusion</dt>
              <dd className="mt-1 text-gray-600">
                Any matched rule rejects the record. Example: <code>{"{field: risk_level, operator: equals, value: HIGH_RISK}"}</code>.
              </dd>
            </div>
            <div>
              <dt className="font-medium text-gray-900">qualification</dt>
              <dd className="mt-1 text-gray-600">
                All rules must pass for QUALIFIED. Failing any sends the record to review.
              </dd>
            </div>
            <div>
              <dt className="font-medium text-gray-900">review</dt>
              <dd className="mt-1 text-gray-600">
                Any matched rule flags the record for human review.
              </dd>
            </div>
            <div>
              <dt className="font-medium text-gray-900">min_confidence</dt>
              <dd className="mt-1 text-gray-600">Records below this confidence go to review (0.0–1.0).</dd>
            </div>
            <div>
              <dt className="font-medium text-gray-900">risk_threshold</dt>
              <dd className="mt-1 text-gray-600">
                HIGH_RISK or MEDIUM_RISK: the level at which the risk screening rejects records outright.
              </dd>
            </div>
          </dl>
        </Card>
        <Card title="Operators">
          <div className="flex flex-wrap gap-1.5">
            {["exists", "not_exists", "equals", "not_equals", "contains", "not_contains", "starts_with", "ends_with",
              "is_empty", "is_not_empty", "in", "not_in", "matches_regex"].map((op) => (
              <span key={op} className="rounded bg-gray-100 px-2 py-0.5 text-xs font-mono text-gray-700">
                {op}
              </span>
            ))}
          </div>
          <p className="mt-3 text-xs text-gray-500">
            Field paths use dot notation, e.g. <code>classifications.business_type</code> or{" "}
            <code>normalized_data.email</code>. Logic: AND / OR.
          </p>
        </Card>
      </div>
    </div>
  );
}