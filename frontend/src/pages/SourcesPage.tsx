import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  formatApiError,
  getDocument,
  getDocumentChunks,
  listDocuments,
  listSources,
} from "../lib/api";
import type { ChunkOut, DocumentOut, SourceOut } from "../lib/types";
import { ErrorPanel } from "../components/ErrorPanel";
import { LoadingPanel } from "../components/LoadingPanel";
import { Badge } from "../components/Badge";

const STATUS_OPTIONS = ["active", "withdrawn", "superseded", "retracted"] as const;

export function SourcesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [sources, setSources] = useState<SourceOut[]>([]);
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<DocumentOut | null>(null);
  const [chunks, setChunks] = useState<ChunkOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const q = searchParams.get("q") ?? "";
  const sourceId = searchParams.get("source_id") ?? "";
  const jurisdiction = searchParams.get("jurisdiction") ?? "";
  const documentType = searchParams.get("document_type") ?? "";
  const evidenceType = searchParams.get("evidence_type") ?? "";
  const status = searchParams.get("status") ?? "";
  const documentParam = searchParams.get("document") ?? "";

  const updateFilter = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  };

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sourceList, docList] = await Promise.all([
        listSources(),
        listDocuments({
          q: q || undefined,
          source_id: sourceId || undefined,
          jurisdiction: jurisdiction || undefined,
          document_type: documentType || undefined,
          evidence_type: evidenceType || undefined,
          status: status || undefined,
          limit: 100,
        }),
      ]);
      setSources(sourceList);
      setDocuments(docList.documents ?? docList.items ?? []);
      setTotal(docList.total);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setLoading(false);
    }
  }, [q, sourceId, jurisdiction, documentType, evidenceType, status]);

  const loadDocumentDetail = useCallback(async (docId: string) => {
    setDetailLoading(true);
    try {
      const [doc, chunkList] = await Promise.all([
        getDocument(docId),
        getDocumentChunks(docId),
      ]);
      setSelected(doc);
      setChunks(chunkList);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  useEffect(() => {
    if (documentParam) {
      void loadDocumentDetail(documentParam);
    }
  }, [documentParam, loadDocumentDetail]);

  return (
    <div className="space-y-6">
      <header>
        <p className="label-rev">[ SOURCE BROWSER ]</p>
        <h2 className="mt-1 text-2xl font-extrabold uppercase tracking-tight">Documents & chunks</h2>
      </header>

      <section className="panel p-4">
        <p className="label-rev mb-3">Filters</p>
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          <div>
            <label htmlFor="filter-q" className="font-mono text-[11px] uppercase">
              Search
            </label>
            <input
              id="filter-q"
              className="field mt-1"
              value={q}
              onChange={(e) => updateFilter("q", e.target.value)}
              placeholder="Title or text…"
            />
          </div>
          <div>
            <label htmlFor="filter-source" className="font-mono text-[11px] uppercase">
              Source
            </label>
            <select
              id="filter-source"
              className="field mt-1"
              value={sourceId}
              onChange={(e) => updateFilter("source_id", e.target.value)}
            >
              <option value="">All sources</option>
              {sources.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="filter-jurisdiction" className="font-mono text-[11px] uppercase">
              Jurisdiction
            </label>
            <input
              id="filter-jurisdiction"
              className="field mt-1"
              value={jurisdiction}
              onChange={(e) => updateFilter("jurisdiction", e.target.value)}
              placeholder="AU, US, …"
            />
          </div>
          <div>
            <label htmlFor="filter-doctype" className="font-mono text-[11px] uppercase">
              Document type
            </label>
            <input
              id="filter-doctype"
              className="field mt-1"
              value={documentType}
              onChange={(e) => updateFilter("document_type", e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="filter-evtype" className="font-mono text-[11px] uppercase">
              Evidence type
            </label>
            <input
              id="filter-evtype"
              className="field mt-1"
              value={evidenceType}
              onChange={(e) => updateFilter("evidence_type", e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="filter-status" className="font-mono text-[11px] uppercase">
              Status
            </label>
            <select
              id="filter-status"
              className="field mt-1"
              value={status}
              onChange={(e) => updateFilter("status", e.target.value)}
            >
              <option value="">All statuses</option>
              {STATUS_OPTIONS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
        </div>
        <p className="mt-3 font-mono text-[11px] opacity-60">{total} document(s) matched</p>
      </section>

      {error ? <ErrorPanel message={error} /> : null}
      {loading ? <LoadingPanel label="Loading documents" /> : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="panel-muted min-h-[200px] overflow-auto">
          <table className="table-dense">
            <thead>
              <tr>
                <th>Title</th>
                <th>Type</th>
                <th>Jurisdiction</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((doc) => (
                <tr
                  key={doc.id}
                  className={
                    selected?.id === doc.id || documentParam === doc.id ? "bg-ink/10" : ""
                  }
                >
                  <td>
                    <button
                      type="button"
                      className="text-left text-sm underline"
                      onClick={() => {
                        updateFilter("document", doc.id);
                        void loadDocumentDetail(doc.id);
                      }}
                    >
                      {doc.title}
                    </button>
                  </td>
                  <td>{doc.document_type}</td>
                  <td>{doc.jurisdiction}</td>
                  <td>
                    {doc.retracted ? (
                      <Badge variant="hazard">retracted</Badge>
                    ) : doc.superseded_by ? (
                      <Badge variant="hazard">superseded</Badge>
                    ) : (
                      doc.status
                    )}
                  </td>
                </tr>
              ))}
              {!loading && documents.length === 0 ? (
                <tr>
                  <td colSpan={4} className="p-4 text-center text-sm opacity-60">
                    No documents found.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </section>

        <section className="panel p-4">
          {detailLoading ? <LoadingPanel label="Loading document" /> : null}
          {!detailLoading && !selected ? (
            <p className="text-sm opacity-60">Select a document to view metadata and chunks.</p>
          ) : null}
          {selected ? (
            <div className="space-y-4">
              <div>
                <p className="label-rev">Document detail</p>
                <h3 className="mt-1 text-lg font-bold uppercase leading-snug">{selected.title}</h3>
                <dl className="mt-3 grid gap-1 font-mono text-[11px] sm:grid-cols-2">
                  <div>
                    <dt className="inline opacity-60">ID: </dt>
                    <dd className="inline break-all">{selected.id}</dd>
                  </div>
                  <div>
                    <dt className="inline opacity-60">Source: </dt>
                    <dd className="inline">{selected.source_id}</dd>
                  </div>
                  <div>
                    <dt className="inline opacity-60">Checksum: </dt>
                    <dd className="inline break-all">{selected.checksum ?? "—"}</dd>
                  </div>
                  <div>
                    <dt className="inline opacity-60">Version: </dt>
                    <dd className="inline">{selected.version ?? "—"}</dd>
                  </div>
                  <div>
                    <dt className="inline opacity-60">Published: </dt>
                    <dd className="inline">{selected.publication_date ?? "—"}</dd>
                  </div>
                  <div>
                    <dt className="inline opacity-60">Updated: </dt>
                    <dd className="inline">{selected.updated_date ?? "—"}</dd>
                  </div>
                  <div>
                    <dt className="inline opacity-60">Licence: </dt>
                    <dd className="inline">{selected.licence ?? "—"}</dd>
                  </div>
                </dl>
                {selected.source_url ? (
                  <p className="mt-2">
                    <a href={selected.source_url} target="_blank" rel="noopener noreferrer">
                      Open original source
                    </a>
                  </p>
                ) : null}
              </div>

              <div>
                <p className="label-rev mb-2">Normalized chunks ({chunks.length})</p>
                <div className="max-h-[480px] space-y-2 overflow-auto border border-border-muted p-2">
                  {chunks.map((chunk) => (
                    <article key={chunk.id} className="border border-border-muted p-2">
                      <p className="font-mono text-[10px] uppercase opacity-60">
                        #{chunk.chunk_index}
                        {chunk.heading ? ` · ${chunk.heading}` : ""}
                        {chunk.embedding_status ? ` · emb: ${chunk.embedding_status}` : ""}
                      </p>
                      <p className="mt-1 whitespace-pre-wrap font-mono text-xs leading-relaxed">
                        {chunk.text}
                      </p>
                    </article>
                  ))}
                  {chunks.length === 0 ? (
                    <p className="text-sm opacity-60">No chunks indexed for this document.</p>
                  ) : null}
                </div>
              </div>
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}
