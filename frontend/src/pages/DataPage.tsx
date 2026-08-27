import { useEffect, useState } from "react";
import { formatApiError, getStatus, listIngestionJobs, listSources } from "../lib/api";
import type { ComponentHealth, IngestionJobOut, SourceOut, StatusResponse } from "../lib/types";
import { ErrorPanel } from "../components/ErrorPanel";
import { LoadingPanel } from "../components/LoadingPanel";
import { Badge } from "../components/Badge";

function componentStatusBadge(status: ComponentHealth["status"]) {
  if (status === "ok") return <Badge>ok</Badge>;
  if (status === "degraded") return <Badge variant="hazard">degraded</Badge>;
  if (status === "down") return <Badge variant="hazard">down</Badge>;
  return <Badge variant="muted">disabled</Badge>;
}

function jobStatusBadge(status: string) {
  const running = ["running", "pending", "in_progress"].includes(status);
  const failed = ["failed", "error"].includes(status);
  if (failed) return <Badge variant="hazard">{status}</Badge>;
  if (running) return <Badge>{status}</Badge>;
  return <Badge variant="muted">{status}</Badge>;
}

export function DataPage() {
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [sources, setSources] = useState<SourceOut[]>([]);
  const [jobs, setJobs] = useState<IngestionJobOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [statusRes, sourceList, jobList] = await Promise.all([
          getStatus(),
          listSources(),
          listIngestionJobs(),
        ]);
        if (!cancelled) {
          setStatus(statusRes);
          setSources(sourceList);
          setJobs(jobList);
        }
      } catch (err) {
        if (!cancelled) setError(formatApiError(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const activeJobs = jobs.filter((j) =>
    ["running", "pending", "in_progress"].includes(j.status),
  );
  const failedJobs = jobs.filter((j) => ["failed", "error"].includes(j.status));

  return (
    <div className="space-y-6">
      <header>
        <p className="label-rev">[ DATA MANAGEMENT ]</p>
        <h2 className="mt-1 text-2xl font-extrabold uppercase tracking-tight">
          Sources, indices & ingestion
        </h2>
      </header>

      {error ? <ErrorPanel message={error} hint="Backend may still be starting up." /> : null}
      {loading ? <LoadingPanel label="Loading data status" /> : null}

      {status ? (
        <section className="panel p-4">
          <p className="label-rev">System components</p>
          <table className="table-dense mt-3">
            <thead>
              <tr>
                <th>Component</th>
                <th>Status</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {status.components.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td>{componentStatusBadge(c.status)}</td>
                  <td className="text-xs opacity-80">{c.detail ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 font-mono text-[11px] opacity-60">
            API v{status.version} · Generation{" "}
            {status.generation_enabled ? "enabled" : "disabled"}
            {status.llm_provider ? ` · ${status.llm_provider}` : ""}
          </p>
        </section>
      ) : null}

      <section className="panel-muted p-4">
        <p className="label-rev">Configured sources</p>
        <table className="table-dense mt-3">
          <thead>
            <tr>
              <th>Name</th>
              <th>Type</th>
              <th>Jurisdiction</th>
              <th>Tier</th>
              <th>Documents</th>
              <th>Chunks</th>
              <th>Enabled</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((s) => (
              <tr key={s.id}>
                <td>
                  <span className="font-semibold">{s.name}</span>
                  <br />
                  <span className="text-[10px] opacity-60">{s.organisation}</span>
                </td>
                <td>{s.source_type}</td>
                <td>{s.jurisdiction}</td>
                <td>T{s.authority_tier}</td>
                <td>{s.document_count}</td>
                <td>{s.chunk_count}</td>
                <td>{s.enabled ? "yes" : "no"}</td>
              </tr>
            ))}
            {!loading && sources.length === 0 ? (
              <tr>
                <td colSpan={7} className="p-4 text-center opacity-60">
                  No sources configured.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <div className="panel p-4">
          <p className="label-rev">Active ingestion jobs</p>
          {activeJobs.length === 0 ? (
            <p className="mt-2 text-sm opacity-60">No active jobs.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {activeJobs.map((j) => (
                <li key={j.id} className="border border-border-muted p-2 font-mono text-xs">
                  <span className="font-semibold">{j.job_type}</span> · {jobStatusBadge(j.status)}
                  <br />
                  Scanned: {j.records_scanned} · Created: {j.documents_created} · Errors:{" "}
                  {j.errors_count}
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="panel p-4">
          <p className="label-rev">Recent errors</p>
          {failedJobs.length === 0 ? (
            <p className="mt-2 text-sm opacity-60">No failed jobs recorded.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {failedJobs.slice(0, 5).map((j) => (
                <li key={j.id} className="border border-hazard p-2 font-mono text-xs">
                  {j.id} · {j.errors_count} error(s)
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section className="panel-muted p-4">
        <p className="label-rev">Ingestion job history</p>
        <table className="table-dense mt-3">
          <thead>
            <tr>
              <th>ID</th>
              <th>Type</th>
              <th>Status</th>
              <th>Started</th>
              <th>Finished</th>
              <th>Docs</th>
              <th>Chunks</th>
              <th>Errors</th>
            </tr>
          </thead>
          <tbody>
            {jobs.map((j) => (
              <tr key={j.id}>
                <td className="max-w-[120px] truncate">{j.id}</td>
                <td>{j.job_type}</td>
                <td>{jobStatusBadge(j.status)}</td>
                <td>{j.started_at ? new Date(j.started_at).toLocaleString() : "—"}</td>
                <td>{j.finished_at ? new Date(j.finished_at).toLocaleString() : "—"}</td>
                <td>{j.documents_created + j.documents_updated}</td>
                <td>{j.chunks_created}</td>
                <td>{j.errors_count}</td>
              </tr>
            ))}
            {!loading && jobs.length === 0 ? (
              <tr>
                <td colSpan={8} className="p-4 text-center opacity-60">
                  No ingestion jobs yet.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </section>
    </div>
  );
}
