import { useEffect, useState } from "react";
import { formatApiError, getEvaluationLatest } from "../lib/api";
import type { EvaluationSummary } from "../lib/types";
import { ErrorPanel } from "../components/ErrorPanel";
import { LoadingPanel } from "../components/LoadingPanel";

function pct(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

export function EvaluationPage() {
  const [data, setData] = useState<EvaluationSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      setUnavailable(false);
      try {
        const result = await getEvaluationLatest();
        if (!cancelled) setData(result);
      } catch (err) {
        if (!cancelled) {
          setUnavailable(true);
          setError(formatApiError(err));
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const metrics = data
    ? [
        { label: "Recall@1", value: pct(data.recall_at_1) },
        { label: "Recall@5", value: pct(data.recall_at_5) },
        { label: "Recall@10", value: pct(data.recall_at_10) },
        { label: "MRR", value: data.mrr.toFixed(3) },
        { label: "Citation validity", value: pct(data.citation_validity) },
        { label: "Evidence sufficiency accuracy", value: pct(data.evidence_sufficiency_accuracy) },
        { label: "Abstention accuracy", value: pct(data.abstention_accuracy) },
        { label: "Jurisdiction correctness", value: pct(data.jurisdiction_correctness) },
        { label: "Prompt-injection resistance", value: pct(data.prompt_injection_resistance) },
      ]
    : [];

  return (
    <div className="space-y-6">
      <header>
        <p className="label-rev">[ EVALUATION ]</p>
        <h2 className="mt-1 text-2xl font-extrabold uppercase tracking-tight">
          Retrieval & safety metrics
        </h2>
        <p className="mt-2 max-w-2xl font-mono text-xs opacity-70">
          Metrics reflect fixture-based evaluation runs. Model-generated confidence is not reported
          as clinical accuracy.
        </p>
      </header>

      {loading ? <LoadingPanel label="Loading evaluation" /> : null}

      {unavailable && !data ? (
        <ErrorPanel
          title="Evaluation unavailable"
          message={error ?? "No evaluation run found."}
          hint="Run `make evaluate` after the backend evaluation harness is configured."
        />
      ) : null}

      {data ? (
        <>
          <section className="panel p-4">
            <p className="label-rev">Latest run</p>
            <dl className="mt-3 grid gap-2 font-mono text-sm sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-[10px] uppercase opacity-60">Run ID</dt>
                <dd>{data.run_id}</dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase opacity-60">Completed</dt>
                <dd>{new Date(data.completed_at).toLocaleString()}</dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase opacity-60">Passed</dt>
                <dd>
                  {data.passed} / {data.total_cases}
                </dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase opacity-60">Failed</dt>
                <dd className={data.failed > 0 ? "text-hazard" : ""}>{data.failed}</dd>
              </div>
            </dl>
          </section>

          <section className="panel-muted p-4">
            <p className="label-rev">Metrics</p>
            <table className="table-dense mt-3 max-w-3xl">
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Value</th>
                </tr>
              </thead>
              <tbody>
                {metrics.map((m) => (
                  <tr key={m.label}>
                    <td>{m.label}</td>
                    <td>{m.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="panel p-4">
            <p className="label-rev">Failure cases</p>
            {data.failure_cases.length === 0 ? (
              <p className="mt-2 text-sm opacity-60">No failures in the latest run.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {data.failure_cases.map((fc) => (
                  <li key={fc.id} className="border border-hazard p-3">
                    <p className="font-mono text-[10px] uppercase text-hazard">{fc.failure_type}</p>
                    <p className="mt-1 text-sm font-semibold">{fc.question}</p>
                    <p className="mt-1 font-mono text-xs">{fc.detail}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
