import { useEffect, useState } from "react";
import { formatApiError, listSources } from "../lib/api";
import type { SourceOut } from "../lib/types";
import { ErrorPanel } from "../components/ErrorPanel";
import { LoadingPanel } from "../components/LoadingPanel";

const STATIC_ATTRIBUTIONS = [
  {
    source: "MDWiki / WikiMed (Kiwix)",
    notice:
      "Encyclopaedic background content. Attribution to MDWiki/WikiMed authors and Kiwix distribution required when displaying passages.",
    licence: "Creative Commons (per article; verify upstream)",
  },
  {
    source: "DailyMed / NLM",
    notice:
      "Structured medicine labels from the U.S. National Library of Medicine. Use NLM source attribution as required.",
    licence: "Public domain / NLM terms",
  },
  {
    source: "PubMed / PMC",
    notice:
      "Metadata and abstracts do not imply full-text redistribution rights. PMC articles carry per-article licences.",
    licence: "Varies per record",
  },
  {
    source: "Therapeutic Guidelines / AMH / NICE",
    notice:
      "Proprietary or syndicated clinical sources require appropriate institutional licences before ingestion.",
    licence: "Commercial / syndication",
  },
];

export function AttributionPage() {
  const [sources, setSources] = useState<SourceOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const list = await listSources();
        if (!cancelled) setSources(list);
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

  return (
    <div className="space-y-6">
      <header>
        <p className="label-rev">[ ATTRIBUTION ]</p>
        <h2 className="mt-1 text-2xl font-extrabold uppercase tracking-tight">
          Source licences & provenance
        </h2>
        <p className="mt-2 max-w-3xl font-mono text-xs leading-relaxed opacity-70">
          ClinTrace preserves licence metadata for every ingested source. Users are responsible for
          ensuring their intended use complies with each source licence. This view does not grant
          redistribution rights.
        </p>
      </header>

      {error ? <ErrorPanel message={error} /> : null}
      {loading ? <LoadingPanel label="Loading sources" /> : null}

      <section className="panel p-4">
        <p className="label-rev">General notices</p>
        <ul className="mt-3 space-y-4">
          {STATIC_ATTRIBUTIONS.map((item) => (
            <li key={item.source} className="border-b border-border-muted pb-4 last:border-0">
              <h3 className="text-sm font-bold uppercase">{item.source}</h3>
              <p className="mt-1 text-sm">{item.notice}</p>
              <p className="mt-1 font-mono text-[11px] opacity-70">Licence: {item.licence}</p>
            </li>
          ))}
        </ul>
      </section>

      <section className="panel-muted p-4">
        <p className="label-rev">Installed sources</p>
        {!loading && sources.length === 0 ? (
          <p className="mt-2 text-sm opacity-60">No sources loaded yet.</p>
        ) : (
          <table className="table-dense mt-3">
            <thead>
              <tr>
                <th>Source</th>
                <th>Organisation</th>
                <th>Type</th>
                <th>Jurisdiction</th>
                <th>Licence</th>
                <th>URL</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((s) => (
                <tr key={s.id}>
                  <td className="font-semibold">{s.name}</td>
                  <td>{s.organisation}</td>
                  <td>{s.source_type}</td>
                  <td>{s.jurisdiction}</td>
                  <td>{s.licence ?? "—"}</td>
                  <td>
                    {s.base_url ? (
                      <a href={s.base_url} target="_blank" rel="noopener noreferrer">
                        Link
                      </a>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <footer className="border border-border-muted p-4 font-mono text-[11px] leading-relaxed opacity-80">
        ClinTrace is a citation-first medical evidence assistant for education and decision support.
        It is not a diagnostic engine. Always verify evidence against authoritative primary sources
        and applicable local regulations.
      </footer>
    </div>
  );
}
