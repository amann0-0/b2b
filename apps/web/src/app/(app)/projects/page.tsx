"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { apiFetch, fmtDate, type Project } from "@/lib/api";
import { Alert, Badge, Button, Card, EmptyState, Input, Label, Select, Spinner, Table, Td } from "@/components/ui";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [clientName, setClientName] = useState("");
  const [projectType, setProjectType] = useState("bpo_qualification");

  const load = useCallback(async () => {
    setProjects(await apiFetch<Project[]>("/api/v1/projects"));
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await apiFetch<Project[]>("/api/v1/projects");
        if (!cancelled) setProjects(data);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load projects");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function createProject(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setCreating(true);
    try {
      await apiFetch<Project>("/api/v1/projects", {
        method: "POST",
        body: JSON.stringify({
          name,
          description: description || null,
          client_name: clientName || null,
          project_type: projectType,
          enrichment_settings: {
            website_validation: true,
            dedupe_enabled: true,
            dedupe_keys: ["email", "website", "company_name", "phone"],
          },
          ai_settings: { enabled: true },
        }),
      });
      setName("");
      setDescription("");
      setClientName("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setCreating(false);
    }
  }

  if (!projects) return <Spinner />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Projects</h1>
        <p className="text-sm text-gray-500">Qualification projects and their datasets</p>
      </div>

      <Card title="New project">
        <form onSubmit={createProject} className="grid gap-4 md:grid-cols-4">
          <div>
            <Label htmlFor="name">Name *</Label>
            <Input id="name" required maxLength={255} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div>
            <Label htmlFor="client">Client name</Label>
            <Input id="client" value={clientName} onChange={(e) => setClientName(e.target.value)} />
          </div>
          <div>
            <Label htmlFor="type">Type</Label>
            <Select id="type" value={projectType} onChange={(e) => setProjectType(e.target.value)}>
              <option value="bpo_qualification">BPO qualification</option>
              <option value="data_preprocessing">Data preprocessing</option>
              <option value="lead_validation">Lead validation</option>
            </Select>
          </div>
          <div className="flex items-end">
            <Button type="submit" disabled={creating || !name.trim()}>
              {creating ? "Creating…" : "Create"}
            </Button>
          </div>
          {description && (
            <div className="md:col-span-4">
              <Label htmlFor="description">Description</Label>
              <Input id="description" value={description} onChange={(e) => setDescription(e.target.value)} />
            </div>
          )}
        </form>
        <p className="mt-2 text-xs text-gray-500">
          Projects default to website validation, deduplication (email/website/company/phone) and AI-assisted
          classification. Rules are editable inside the project.
        </p>
      </Card>

      {error && <Alert kind="error">{error}</Alert>}

      <Card title="All projects">
        {projects.length === 0 ? (
          <EmptyState title="No projects" hint="Create your first project above." />
        ) : (
          <Table headers={["Name", "Type", "Status", "Updated", ""]}>
            {projects.map((p) => (
              <tr key={p.id}>
                <Td>
                  <Link href={`/projects/${p.id}`} className="font-medium text-indigo-600 hover:text-indigo-500">
                    {p.name}
                  </Link>
                  {p.client_name && <div className="text-xs text-gray-500">Client: {p.client_name}</div>}
                </Td>
                <Td className="text-xs text-gray-500">{p.project_type}</Td>
                <Td>
                  <Badge tone={p.status}>{p.status}</Badge>
                </Td>
                <Td className="text-xs text-gray-500">{fmtDate(p.updated_at)}</Td>
                <Td>
                  <Link href={`/projects/${p.id}`} className="text-xs font-medium text-indigo-600 hover:text-indigo-500">
                    Open →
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