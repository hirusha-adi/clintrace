import { useEffect, useState, type FormEvent } from "react";
import {
  formatApiError,
  getSettings,
  getStatus,
  updateSettings,
} from "../lib/api";
import type { RuntimeSettingsOut, StatusResponse } from "../lib/types";
import { ErrorPanel } from "../components/ErrorPanel";
import { LoadingPanel } from "../components/LoadingPanel";

type SettingsForm = RuntimeSettingsOut;

export function SettingsPage() {
  const [settings, setSettings] = useState<SettingsForm | null>(null);
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [settingsApiAvailable, setSettingsApiAvailable] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const statusRes = await getStatus();
        if (cancelled) return;
        setStatus(statusRes);

        try {
          const settingsRes = await getSettings();
          if (!cancelled) {
            setSettings(settingsRes);
            setSettingsApiAvailable(true);
          }
        } catch {
          if (!cancelled) {
            setSettingsApiAvailable(false);
            setSettings({
              default_jurisdiction: statusRes.jurisdiction_default,
              llm_provider: statusRes.llm_provider ?? "ollama",
              llm_model: statusRes.llm_model ?? "",
              llm_enabled: statusRes.generation_enabled,
              embedding_model: "BAAI/bge-m3",
              reranker_enabled: false,
              bm25_top_k: 20,
              vector_top_k: 20,
              max_evidence_chunks: 12,
              query_logging_enabled: false,
              pubmed_enabled: false,
              bind_host: "127.0.0.1",
              emergency_number: "000",
              api_key_configured: false,
            });
          }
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

  const handleChange = <K extends keyof SettingsForm>(key: K, value: SettingsForm[K]) => {
    setSettings((prev) => (prev ? { ...prev, [key]: value } : prev));
    setSaveMessage(null);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!settings || !settingsApiAvailable) return;

    setSaving(true);
    setError(null);
    setSaveMessage(null);
    try {
      const updated = await updateSettings({
        default_jurisdiction: settings.default_jurisdiction,
        llm_provider: settings.llm_provider,
        llm_model: settings.llm_model,
        llm_enabled: settings.llm_enabled,
        embedding_model: settings.embedding_model,
        reranker_enabled: settings.reranker_enabled,
        bm25_top_k: settings.bm25_top_k,
        vector_top_k: settings.vector_top_k,
        max_evidence_chunks: settings.max_evidence_chunks,
        query_logging_enabled: settings.query_logging_enabled,
        pubmed_enabled: settings.pubmed_enabled,
        emergency_number: settings.emergency_number,
      });
      setSettings(updated);
      setSaveMessage("Settings saved.");
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <header>
        <p className="label-rev">[ SETTINGS ]</p>
        <h2 className="mt-1 text-2xl font-extrabold uppercase tracking-tight">
          Runtime configuration
        </h2>
        <p className="mt-2 font-mono text-xs opacity-70">
          Non-secret settings only. API keys are never displayed after configuration.
        </p>
      </header>

      {loading ? <LoadingPanel label="Loading settings" /> : null}
      {error ? <ErrorPanel message={error} /> : null}

      {!settingsApiAvailable && settings ? (
        <div className="panel-muted p-3 font-mono text-xs">
          Settings API not available — displaying read-only values from status endpoint. Edit via
          environment variables or backend configuration.
        </div>
      ) : null}

      {settings ? (
        <form className="panel max-w-3xl space-y-4 p-4 md:p-6" onSubmit={handleSubmit}>
          <fieldset className="space-y-3">
            <legend className="label-rev">Retrieval & generation</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="default_jurisdiction" className="font-mono text-[11px] uppercase">
                  Default jurisdiction
                </label>
                <input
                  id="default_jurisdiction"
                  className="field mt-1"
                  value={settings.default_jurisdiction}
                  disabled={!settingsApiAvailable}
                  onChange={(e) => handleChange("default_jurisdiction", e.target.value)}
                />
              </div>
              <div>
                <label htmlFor="llm_provider" className="font-mono text-[11px] uppercase">
                  LLM provider
                </label>
                <input
                  id="llm_provider"
                  className="field mt-1"
                  value={settings.llm_provider}
                  disabled={!settingsApiAvailable}
                  onChange={(e) => handleChange("llm_provider", e.target.value)}
                />
              </div>
              <div>
                <label htmlFor="llm_model" className="font-mono text-[11px] uppercase">
                  Model name
                </label>
                <input
                  id="llm_model"
                  className="field mt-1"
                  value={settings.llm_model}
                  disabled={!settingsApiAvailable}
                  onChange={(e) => handleChange("llm_model", e.target.value)}
                />
              </div>
              <div>
                <label htmlFor="embedding_model" className="font-mono text-[11px] uppercase">
                  Embedding model
                </label>
                <input
                  id="embedding_model"
                  className="field mt-1"
                  value={settings.embedding_model}
                  disabled={!settingsApiAvailable}
                  onChange={(e) => handleChange("embedding_model", e.target.value)}
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={settings.llm_enabled}
                disabled={!settingsApiAvailable}
                onChange={(e) => handleChange("llm_enabled", e.target.checked)}
              />
              Generation enabled
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={settings.reranker_enabled}
                disabled={!settingsApiAvailable}
                onChange={(e) => handleChange("reranker_enabled", e.target.checked)}
              />
              Reranker enabled
            </label>
          </fieldset>

          <fieldset className="space-y-3">
            <legend className="label-rev">Retrieval limits</legend>
            <div className="grid gap-3 sm:grid-cols-3">
              {(
                [
                  ["bm25_top_k", "BM25 top-K"],
                  ["vector_top_k", "Vector top-K"],
                  ["max_evidence_chunks", "Max evidence chunks"],
                ] as const
              ).map(([key, label]) => (
                <div key={key}>
                  <label htmlFor={key} className="font-mono text-[11px] uppercase">
                    {label}
                  </label>
                  <input
                    id={key}
                    type="number"
                    min={1}
                    className="field mt-1"
                    value={settings[key]}
                    disabled={!settingsApiAvailable}
                    onChange={(e) => handleChange(key, Number(e.target.value))}
                  />
                </div>
              ))}
            </div>
          </fieldset>

          <fieldset className="space-y-3">
            <legend className="label-rev">External access & privacy</legend>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={settings.pubmed_enabled}
                disabled={!settingsApiAvailable}
                onChange={(e) => handleChange("pubmed_enabled", e.target.checked)}
              />
              PubMed API enabled
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={settings.query_logging_enabled}
                disabled={!settingsApiAvailable}
                onChange={(e) => handleChange("query_logging_enabled", e.target.checked)}
              />
              Query logging enabled
            </label>
            <div>
              <label htmlFor="api_key_status" className="font-mono text-[11px] uppercase">
                API key
              </label>
              <input
                id="api_key_status"
                className="field mt-1"
                readOnly
                value={settings.api_key_configured ? "Configured (hidden)" : "Not configured"}
                aria-describedby="api-key-hint"
              />
              <p id="api-key-hint" className="mt-1 font-mono text-[10px] opacity-60">
                Secret values are never shown after initial configuration.
              </p>
            </div>
          </fieldset>

          <fieldset className="space-y-3">
            <legend className="label-rev">Safety display</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="bind_host" className="font-mono text-[11px] uppercase">
                  Bind host (read-only)
                </label>
                <input id="bind_host" className="field mt-1" readOnly value={settings.bind_host} />
              </div>
              <div>
                <label htmlFor="emergency_number" className="font-mono text-[11px] uppercase">
                  Emergency number
                </label>
                <input
                  id="emergency_number"
                  className="field mt-1"
                  value={settings.emergency_number}
                  disabled={!settingsApiAvailable}
                  onChange={(e) => handleChange("emergency_number", e.target.value)}
                />
              </div>
            </div>
          </fieldset>

          {status ? (
            <p className="font-mono text-[11px] opacity-60">
              Backend status: {status.status} · v{status.version}
            </p>
          ) : null}

          {settingsApiAvailable ? (
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving…" : "Save settings"}
            </button>
          ) : null}
          {saveMessage ? (
            <p className="font-mono text-sm" role="status">
              {saveMessage}
            </p>
          ) : null}
        </form>
      ) : null}
    </div>
  );
}
