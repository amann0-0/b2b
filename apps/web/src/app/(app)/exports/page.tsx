"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  apiFetch,
  fmtDate,
  type Dataset,
  type Export,
  type Project,
} from "@/lib/api";
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Select,
  Table,
  Td,
} from "@/components/ui";

const FORMATS = ["csv", "json", "jsonl", "xlsx"];

export default function ExportsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [datasetId, setDatasetId] = useState("");
  const [format, setFormat] = useState("csv");
  const [decision, setDecision] = useState("QUALIFIED");
  const [creating, setCreating] = useState(false);
  const [exports, setExports] = useState<Export[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadExports = useCallback(async () => {
    if (!projectId) {
      setExports([]);
      return;
    }
    setExports(await apiFetch<Export[]>(`/api/v1/exports?project_id=${projectId}`));
  }, [projectId]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const p = await apiFetch<Project[]>("/api/v1/projects");
        if (cancelled) return;
        setProjects(p);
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
      setDatasets([]);
      setDatasetId("");
      setExports([]);
      return;
    }
    let cancelled = false;
    apiFetch<Dataset[]>(`/api/v1/datasets?project_id=${projectId}`)
      .then((d) => {
        if (!cancelled) setDatasets(d);
      })
      .catch(() => {});
    loadExports();
    return () => {
      cancelled = true;
    };
  }, [projectId, loadExports]);

  async function createExport(e: FormEvent) {
    e.preventDefault();
    if (!datasetId) return;
    setCreating(true);
    setError(null);
    try {
      await apiFetch<Export>("/api/v1/exports", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: datasetId,
          file_format: format,
          filters: { decision },
        }),
      });
      await loadExports();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create export");
    } finally {
      setCreating(false);
    }
  }

  const refresh = useCallback(async () => {
    await loadExports();
  }, [loadExports]);

  useEffect(() => {
    if (!exports.some((x) => x.status === "QUEUED" || x.status === "GENERATING")) return;
    const timer = setTimeout(refresh, 1500);
    return () => clearTimeout(timer);
  }, [exports, refresh]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Exports</h1>
        <p className="text-sm text-gray-500">Export processed records for delivery to your client</p>
      </div>

      <Card title="New export">
        <form onSubmit={createExport} className="grid gap-4 md:grid-cols-5">
          <div>
            <Select value={projectId} onChange={(e) => setProjectId(e.target.value)} required>
              <option value="">Project…</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Select value={datasetId} onChange={(e) => setDatasetId(e.target.value)} required disabled={!projectId}>
              <option value="">Dataset…</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.row_count} rows)
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Select value={format} onChange={(e) => setFormat(e.target.value)}>
              {FORMATS.map((f) => (
                <option key={f} value={f}>
                  {f.toUpperCase()}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Select value={decision} onChange={(e) => setDecision(e.target.value)}>
              <option value="QUALIFIED">Qualified only</option>
              <option value="">All decisions</option>
              <option value="REJECTED">Rejected only</option>
              <option value="REVIEW_REQUIRED">Review required</option>
            </Select>
          </div>
          <div className="flex items-end">
            <Button type="submit" className="w-full" disabled={creating || !datasetId}>
              {creating ? "Creating…" : "Export"}
            </Button>
          </div>
        </form>
      </Card>

      {error && <Alert kind="error">{error}</Alert>}

      <Card title="Your exports">
        {exports.length === 0 ? (
          <EmptyState title="No exports yet" hint="Exports you create appear here with download links." />
        ) : (
          <Table headers={["Format", "Dataset", "Filter", "Rows", "Status", "Created", "Download"]}>
            {exports.map((x) => (
              <tr key={x.id}>
                <Td className="font-mono text-xs">{x.file_format}</Td>
                <Td className="text-xs text-gray-600">{x.dataset_id ? x.dataset_id.slice(0, 8) : "—"}</Td>
                <Td className="text-xs text-gray-500">
                  {typeof x.filters.decision === "string" ? x.filters.decision : "all"}
                </Td>
                <Td>{x.row_count}</Td>
                <Td>
                  <Badge tone={x.status}>{x.status}</Badge>
                  {x.error_message && <div className="mt-1 text-xs text-red-600">{x.error_message}</div>}
                </Td>
                <Td className="text-xs text-gray-500">{fmtDate(x.created_at)}</Td>
                <Td>
                  {x.status === "COMPLETED" && x.download_url ? (
                    <a
                      href={x.download_url}
                      className="text-xs font-medium text-indigo-600 hover:text-indigo-500"
                    >
                      Download ↓
                    </a>
                  ) : x.status === "COMPLETED" ? (
                    <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={refresh}>
                      Get link
                    </Button>
                  ) : (
                    <span className="text-xs text-gray-400">—</span>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  );
}