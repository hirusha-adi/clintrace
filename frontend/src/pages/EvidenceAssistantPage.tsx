import { useCallback, useMemo, useRef, useState, type FormEvent } from "react";
import { formatApiError, isNetworkError, postQuery } from "../lib/api";
import type { QueryResponse } from "../lib/types";
import { JURISDICTIONS, QUERY_MODES } from "../lib/types";
import { ErrorPanel } from "../components/ErrorPanel";
import { LoadingPanel } from "../components/LoadingPanel";
import { EvidenceTabs } from "../components/EvidenceTabs";
import { renderTextWithCitations } from "../components/CitationLink";

interface PatientContext {
  age?: string;
  sex?: string;
  conditions?: string;
  medicines?: string;
  allergies?: string;
}

const defaultPatient: PatientContext = {
  age: "",
  sex: "",
  conditions: "",
  medicines: "",
  allergies: "",
};

function sufficiencyClass(value: string): string {
  switch (value) {
    case "sufficient":
      return "border-ink";
    case "borderline":
      return "border-ink border-dashed";
    case "insufficient":
    case "clarification_needed":
      return "border-hazard";
    default:
      return "border-ink";
  }
}

export function EvidenceAssistantPage() {
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState("auto");
  const [jurisdiction, setJurisdiction] = useState("AU");
  const [patient, setPatient] = useState<PatientContext>(defaultPatient);
  const [retrievalOnly, setRetrievalOnly] = useState(false);
  const [generateAnswer, setGenerateAnswer] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<QueryResponse | null>(null);
  const [selectedCitation, setSelectedCitation] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const citationMap = useMemo(() => {
    const map = new Map<string, string>();
    if (!result) return map;
    for (const items of Object.values(result.evidence.lanes)) {
      for (const item of items) {
        map.set(item.citation_id, item.document_id);
      }
    }
    if (result.synthesis) {
      for (const c of result.synthesis.citations) {
        map.set(c.citation_id, c.document_id);
      }
    }
    return map;
  }, [result]);

  const handleCancel = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
  }, []);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim()) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);
    setResult(null);
    setSelectedCitation(null);

    const patient_context: Record<string, unknown> = {};
    if (patient.age) patient_context.age = patient.age;
    if (patient.sex) patient_context.sex = patient.sex;
    if (patient.conditions)
      patient_context.conditions = patient.conditions.split(",").map((s) => s.trim()).filter(Boolean);
    if (patient.medicines)
      patient_context.medicines = patient.medicines.split(",").map((s) => s.trim()).filter(Boolean);
    if (patient.allergies)
      patient_context.allergies = patient.allergies.split(",").map((s) => s.trim()).filter(Boolean);

    try {
      const response = await postQuery(
        {
          query: question.trim(),
          mode,
          jurisdiction,
          retrieval_only: retrievalOnly,
          generate_answer: generateAnswer && !retrievalOnly,
          patient_context: Object.keys(patient_context).length ? patient_context : null,
        },
        controller.signal,
      );
      if (!controller.signal.aborted) {
        setResult(response);
      }
    } catch (err) {
      if (controller.signal.aborted) return;
      const hint = isNetworkError(err)
        ? "Ensure the backend is running at http://127.0.0.1:8000"
        : undefined;
      setError(hint ? `${formatApiError(err)} — ${hint}` : formatApiError(err));
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
        abortRef.current = null;
      }
    }
  };

  const scrollToCitation = (id: string) => {
    setSelectedCitation(id);
    document.getElementById(`citation-${id}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  const evidence = result?.evidence;
  const synthesis = result?.synthesis;

  return (
    <div className="space-y-6">
      <header>
        <p className="label-rev">[ EVIDENCE ASSISTANT ]</p>
        <h2 className="mt-1 text-2xl font-extrabold uppercase tracking-tight md:text-3xl">
          Query medical evidence
        </h2>
      </header>

      <form className="panel space-y-4 p-4 md:p-6" onSubmit={handleSubmit}>
        <div>
          <label htmlFor="question" className="label-rev block">
            Question
          </label>
          <textarea
            id="question"
            className="field mt-1 min-h-[120px] resize-y"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Enter a clinical question…"
            required
            aria-describedby="question-hint"
          />
          <p id="question-hint" className="mt-1 font-mono text-[11px] opacity-60">
            Do not include patient identifiers. Context fields below are optional.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <div>
            <label htmlFor="mode" className="label-rev block">
              Mode
            </label>
            <select
              id="mode"
              className="field mt-1"
              value={mode}
              onChange={(e) => setMode(e.target.value)}
            >
              {QUERY_MODES.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="jurisdiction" className="label-rev block">
              Jurisdiction
            </label>
            <select
              id="jurisdiction"
              className="field mt-1"
              value={jurisdiction}
              onChange={(e) => setJurisdiction(e.target.value)}
            >
              {JURISDICTIONS.map((j) => (
                <option key={j.value} value={j.value}>
                  {j.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col justify-end gap-2">
            <label className="flex cursor-pointer items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={retrievalOnly}
                onChange={(e) => {
                  setRetrievalOnly(e.target.checked);
                  if (e.target.checked) setGenerateAnswer(false);
                }}
              />
              Retrieval only
            </label>
            <label className="flex cursor-pointer items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={generateAnswer}
                disabled={retrievalOnly}
                onChange={(e) => setGenerateAnswer(e.target.checked)}
              />
              Generate answer
            </label>
          </div>
        </div>

        <fieldset className="border border-border-muted p-3">
          <legend className="label-rev px-1">Optional patient context</legend>
          <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {(
              [
                ["age", "Age range"],
                ["sex", "Sex"],
                ["conditions", "Conditions (comma-separated)"],
                ["medicines", "Current medicines"],
                ["allergies", "Allergies"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <label htmlFor={`patient-${key}`} className="font-mono text-[11px] uppercase">
                  {label}
                </label>
                <input
                  id={`patient-${key}`}
                  className="field mt-1"
                  value={patient[key]}
                  onChange={(e) => setPatient((p) => ({ ...p, [key]: e.target.value }))}
                />
              </div>
            ))}
          </div>
        </fieldset>

        <div className="flex flex-wrap gap-2">
          <button type="submit" className="btn btn-primary" disabled={loading || !question.trim()}>
            Submit query
          </button>
          <button
            type="button"
            className="btn"
            onClick={handleCancel}
            disabled={!loading}
          >
            Cancel
          </button>
        </div>
      </form>

      {loading ? <LoadingPanel label="Retrieving evidence" /> : null}
      {error ? (
        <ErrorPanel
          message={error}
          hint="The API may be unavailable. Retrieval-only mode works without a generative model."
        />
      ) : null}

      {evidence ? (
        <section className="space-y-4" aria-live="polite">
          <div
            className={[
              "panel p-4",
              sufficiencyClass(evidence.evidence_sufficiency),
            ].join(" ")}
          >
            <p className="label-rev">Evidence sufficiency</p>
            <p className="mt-1 text-lg font-extrabold uppercase">
              {evidence.evidence_sufficiency.replace(/_/g, " ")}
            </p>
            {evidence.retrieval_warnings.length > 0 ? (
              <ul className="mt-2 list-inside list-disc font-mono text-xs">
                {evidence.retrieval_warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            ) : null}
            {evidence.escalate_emergency ? (
              <p className="mt-2 border border-hazard p-2 font-mono text-sm text-hazard">
                Emergency escalation flagged — contact local emergency services if clinically indicated.
              </p>
            ) : null}
          </div>

          {synthesis && !retrievalOnly ? (
            <article className="panel p-4 md:p-6">
              <p className="label-rev">[ ANSWER ]</p>
              {synthesis.abstained ? (
                <p className="mt-2 border border-hazard p-3 font-mono text-sm text-hazard">
                  Abstained: {synthesis.abstention_reason ?? "Insufficient evidence"}
                </p>
              ) : null}
              <div className="mt-3 space-y-3 text-sm leading-relaxed">
                <p>{renderTextWithCitations(synthesis.summary, citationMap, scrollToCitation)}</p>
                {synthesis.evidence_based_explanation ? (
                  <div>
                    <p className="label-rev mb-1">Explanation</p>
                    <p>
                      {renderTextWithCitations(
                        synthesis.evidence_based_explanation,
                        citationMap,
                        scrollToCitation,
                      )}
                    </p>
                  </div>
                ) : null}
                {synthesis.key_points.length > 0 ? (
                  <div>
                    <p className="label-rev mb-1">Key points</p>
                    <ul className="list-inside list-disc space-y-1">
                      {synthesis.key_points.map((pt, i) => (
                        <li key={i}>{renderTextWithCitations(pt, citationMap, scrollToCitation)}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            </article>
          ) : null}

          {(synthesis?.conflicts.length ||
            synthesis?.uncertainties.length ||
            synthesis?.missing_information.length ||
            evidence.conflicts.length) ? (
            <section className="panel-muted p-4">
              <p className="label-rev">Conflicts / uncertainty / missing info</p>
              {synthesis?.conflicts.map((c, i) => (
                <p key={`sc-${i}`} className="mt-2 font-mono text-xs">
                  Conflict: {c}
                </p>
              ))}
              {evidence.conflicts.map((c) => (
                <div key={c.topic} className="mt-2 border-t border-border-muted pt-2">
                  <p className="text-sm font-semibold">{c.topic}</p>
                  <p className="font-mono text-xs">{c.summary ?? c.description}</p>
                  <p className="mt-1 font-mono text-[10px] opacity-70">
                    Citations: {c.citation_ids.join(", ")}
                  </p>
                </div>
              ))}
              {synthesis?.uncertainties.length ? (
                <ul className="mt-2 list-inside list-disc font-mono text-xs">
                  {synthesis.uncertainties.map((u, i) => (
                    <li key={i}>{u}</li>
                  ))}
                </ul>
              ) : null}
              {synthesis?.missing_information.length ? (
                <div className="mt-3">
                  <p className="label-rev">Missing information</p>
                  <ul className="mt-1 list-inside list-disc font-mono text-xs">
                    {synthesis.missing_information.map((m, i) => (
                      <li key={i}>{m}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {synthesis?.suggested_questions_for_a_clinician.length ? (
                <div className="mt-3">
                  <p className="label-rev">Suggested clinician questions</p>
                  <ul className="mt-1 list-inside list-disc text-xs">
                    {synthesis.suggested_questions_for_a_clinician.map((q, i) => (
                      <li key={i}>{q}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </section>
          ) : null}

          {evidence.red_flags.length > 0 ? (
            <div className="border border-hazard p-4">
              <p className="label-rev text-hazard">Red flags</p>
              <ul className="mt-2 list-inside list-disc font-mono text-sm text-hazard">
                {evidence.red_flags.map((f) => (
                  <li key={f}>{f}</li>
                ))}
              </ul>
            </div>
          ) : null}

          <EvidenceTabs
            lanes={evidence.lanes}
            selectedCitationId={selectedCitation}
            onCitationSelect={scrollToCitation}
          />

          {evidence.timings_ms && Object.keys(evidence.timings_ms).length > 0 ? (
            <details className="panel-muted p-3">
              <summary className="label-rev cursor-pointer">Telemetry</summary>
              <dl className="mt-2 grid gap-1 font-mono text-[11px] sm:grid-cols-3">
                {Object.entries(evidence.timings_ms).map(([k, v]) => (
                  <div key={k}>
                    <dt className="inline opacity-60">{k}: </dt>
                    <dd className="inline">{v.toFixed(1)} ms</dd>
                  </div>
                ))}
              </dl>
            </details>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}