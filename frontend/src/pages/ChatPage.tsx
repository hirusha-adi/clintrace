import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { formatApiError, isNetworkError, streamQuery } from "../lib/api";
import type { EvidenceItem, EvidencePackage, QueryResponse, SynthesisResult } from "../lib/types";
import { renderTextWithCitations } from "../components/CitationLink";

interface PatientDetails {
  age: string;
  sex: string;
  conditions: string;
  medicines: string;
  allergies: string;
}

interface LiveLog {
  id: string;
  stage: string;
  message: string;
  event?: string;
  latency_ms?: number;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  response?: QueryResponse;
  error?: string;
  thinking?: string;
  streamText?: string;
  logs?: LiveLog[];
  streaming?: boolean;
}

interface ChatThread {
  id: string;
  title: string;
  updatedAt: number;
  messages: ChatMessage[];
  patient: PatientDetails;
}

const EMPTY_PATIENT: PatientDetails = {
  age: "",
  sex: "",
  conditions: "",
  medicines: "",
  allergies: "",
};

const STORAGE_KEY = "clintrace.chats.v1";

const SUGGESTIONS = [
  "What is first-line treatment for hypertension in Australia?",
  "Explain ACE inhibitor contraindications briefly",
  "Summarise lifestyle advice for type 2 diabetes",
  "What does MDWiki say about atrial fibrillation?",
];

function loadThreads(): ChatThread[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as ChatThread[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveThreads(threads: ChatThread[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(threads));
}

function titleFromQuestion(q: string): string {
  const compact = q.trim().replace(/\s+/g, " ");
  return compact.length > 42 ? `${compact.slice(0, 42)}…` : compact || "New chat";
}

function allEvidence(response: QueryResponse | { evidence?: EvidencePackage }): EvidenceItem[] {
  if (!response.evidence) return [];
  return Object.values(response.evidence.lanes).flat();
}

function IconEdit({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
    </svg>
  );
}

function IconSearch({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="11" cy="11" r="7" />
      <path d="M20 20l-3.5-3.5" />
    </svg>
  );
}

function IconSidebar({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M9 4v16" />
    </svg>
  );
}

function IconPlus({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

function IconSend({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor">
      <path d="M12 4l-1.4 1.4 5.6 5.6H4v2h12.2l-5.6 5.6L12 20l8-8-8-8z" transform="rotate(-90 12 12)" />
    </svg>
  );
}

function IconUser({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="12" cy="8" r="3.5" />
      <path d="M5 19a7 7 0 0 1 14 0" />
    </svg>
  );
}

function AnswerBody({
  synthesis,
  evidence,
  streamText,
  streaming,
  onCite,
}: {
  synthesis: SynthesisResult | null | undefined;
  evidence: EvidenceItem[];
  streamText?: string;
  streaming?: boolean;
  onCite: (id: string) => void;
}) {
  const citationMap = new Map(evidence.map((e) => [e.citation_id, e.document_id]));

  if (streaming && !synthesis) {
    return (
      <pre className="max-h-72 overflow-auto whitespace-pre-wrap font-mono text-[12px] leading-relaxed text-muted">
        {streamText || "Generating…"}
        <span className="animate-pulse">▍</span>
      </pre>
    );
  }

  if (!synthesis) {
    return <p className="text-[15px] leading-7 text-muted">Evidence retrieved. Sources are below.</p>;
  }

  if (synthesis.abstained) {
    return (
      <div className="space-y-2 text-[15px] leading-7">
        <p className="rounded-2xl border border-hazard/40 bg-hazard/10 px-4 py-3 text-hazard">
          {synthesis.summary || "Could not generate a safe answer from the available evidence."}
        </p>
        {synthesis.abstention_reason ? (
          <p className="font-mono text-xs text-faint">{synthesis.abstention_reason}</p>
        ) : null}
      </div>
    );
  }

  return (
    <div className="space-y-3 text-[15px] leading-7 text-text">
      <p>{renderTextWithCitations(synthesis.summary, citationMap, onCite)}</p>
      {synthesis.evidence_based_explanation ? (
        <p className="text-muted">
          {renderTextWithCitations(synthesis.evidence_based_explanation, citationMap, onCite)}
        </p>
      ) : null}
      {synthesis.key_points.length > 0 ? (
        <ul className="list-inside list-disc space-y-1 text-muted">
          {synthesis.key_points.map((pt, i) => (
            <li key={i}>{renderTextWithCitations(pt, citationMap, onCite)}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function ThinkingPanel({ text, openDefault }: { text: string; openDefault?: boolean }) {
  if (!text.trim()) return null;
  return (
    <details open={openDefault} className="mb-3 overflow-hidden rounded-2xl border border-border bg-bg/40">
      <summary className="cursor-pointer px-3 py-2 text-xs text-muted">Thinking</summary>
      <pre className="max-h-44 overflow-auto whitespace-pre-wrap border-t border-border px-3 py-2 font-mono text-[11px] leading-relaxed text-faint">
        {text}
      </pre>
    </details>
  );
}

function LogsPanel({ logs, openDefault }: { logs: LiveLog[]; openDefault?: boolean }) {
  if (!logs.length) return null;
  return (
    <details open={openDefault} className="mb-3 overflow-hidden rounded-2xl border border-border bg-bg/40">
      <summary className="cursor-pointer px-3 py-2 text-xs text-muted">
        Live pipeline · {logs.length} events
      </summary>
      <div className="max-h-48 overflow-auto border-t border-border font-mono text-[10px] leading-snug text-faint">
        {logs.map((log) => (
          <div key={log.id} className="border-b border-border/60 px-3 py-1.5 last:border-0">
            <span className="text-muted">{log.event || "—"}</span>
            {" · "}
            {log.stage} · {log.message}
            {log.latency_ms != null ? ` · ${Math.round(log.latency_ms)}ms` : ""}
          </div>
        ))}
      </div>
    </details>
  );
}

function SourcesPanel({
  items,
  selectedId,
}: {
  items: EvidenceItem[];
  selectedId: string | null;
}) {
  if (!items.length) return null;
  return (
    <div className="mt-4 space-y-2">
      <p className="text-xs font-medium text-muted">Sources</p>
      {items.map((item) => (
        <details
          key={item.chunk_id}
          id={`citation-${item.citation_id}`}
          open={selectedId === item.citation_id}
          className="overflow-hidden rounded-2xl border border-border bg-bg/30"
        >
          <summary className="cursor-pointer px-3 py-2 text-xs text-muted">
            [{item.citation_id}] {item.source_name} — {item.title}
          </summary>
          <p className="whitespace-pre-wrap border-t border-border px-3 py-2 text-sm leading-relaxed text-muted">
            {item.passage}
          </p>
        </details>
      ))}
    </div>
  );
}

export function ChatPage() {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [threads, setThreads] = useState<ChatThread[]>(() => loadThreads());
  const [activeId, setActiveId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [showPatient, setShowPatient] = useState(false);
  const [loading, setLoading] = useState(false);
  const [selectedCitation, setSelectedCitation] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);

  const active = useMemo(
    () => threads.find((t) => t.id === activeId) ?? null,
    [threads, activeId],
  );
  const messages = active?.messages ?? [];
  const patient = active?.patient ?? EMPTY_PATIENT;

  useEffect(() => {
    saveThreads(threads);
  }, [threads]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, loading]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return threads;
    return threads.filter((t) => t.title.toLowerCase().includes(q));
  }, [threads, search]);

  const ensureActiveThread = (seed?: Partial<ChatThread>): string => {
    if (activeId && threads.some((t) => t.id === activeId)) return activeId;
    const id = crypto.randomUUID();
    const thread: ChatThread = {
      id,
      title: seed?.title || "New chat",
      updatedAt: Date.now(),
      messages: [],
      patient: { ...EMPTY_PATIENT },
      ...seed,
    };
    setThreads((prev) => [thread, ...prev]);
    setActiveId(id);
    return id;
  };

  const newChat = () => {
    abortRef.current?.abort();
    setLoading(false);
    const id = crypto.randomUUID();
    setThreads((prev) => [
      {
        id,
        title: "New chat",
        updatedAt: Date.now(),
        messages: [],
        patient: { ...EMPTY_PATIENT },
      },
      ...prev,
    ]);
    setActiveId(id);
    setInput("");
    setShowPatient(false);
    setSelectedCitation(null);
    inputRef.current?.focus();
  };

  const updateThread = (id: string, patch: Partial<ChatThread> | ((t: ChatThread) => ChatThread)) => {
    setThreads((prev) =>
      prev.map((t) => {
        if (t.id !== id) return t;
        return typeof patch === "function" ? patch(t) : { ...t, ...patch, updatedAt: Date.now() };
      }),
    );
  };

  const patchAssistant = (threadId: string, msgId: string, patch: Partial<ChatMessage>) => {
    updateThread(threadId, (t) => ({
      ...t,
      updatedAt: Date.now(),
      messages: t.messages.map((m) => (m.id === msgId ? { ...m, ...patch } : m)),
    }));
  };

  const setPatientField = (key: keyof PatientDetails, value: string) => {
    const id = ensureActiveThread();
    updateThread(id, (t) => ({
      ...t,
      patient: { ...t.patient, [key]: value },
    }));
  };

  const send = async (event?: FormEvent, preset?: string) => {
    event?.preventDefault();
    const question = (preset ?? input).trim();
    if (!question || loading) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const threadId = ensureActiveThread({ title: titleFromQuestion(question) });
    const currentPatient =
      threads.find((t) => t.id === threadId)?.patient ??
      (activeId === threadId ? patient : EMPTY_PATIENT);

    const userMsg: ChatMessage = { id: crypto.randomUUID(), role: "user", text: question };
    const assistantId = crypto.randomUUID();
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      text: "",
      thinking: "",
      streamText: "",
      logs: [],
      streaming: true,
    };

    updateThread(threadId, (t) => ({
      ...t,
      title: t.messages.length === 0 ? titleFromQuestion(question) : t.title,
      messages: [...t.messages, userMsg, assistantMsg],
    }));
    setActiveId(threadId);
    setInput("");
    setLoading(true);
    setSelectedCitation(null);

    const patient_context: Record<string, unknown> = {};
    if (currentPatient.age) patient_context.age = currentPatient.age;
    if (currentPatient.sex) patient_context.sex = currentPatient.sex;
    if (currentPatient.conditions) {
      patient_context.conditions = currentPatient.conditions
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    }
    if (currentPatient.medicines) {
      patient_context.medicines = currentPatient.medicines
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    }
    if (currentPatient.allergies) {
      patient_context.allergies = currentPatient.allergies
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    }

    let thinking = "";
    let streamText = "";
    let logs: LiveLog[] = [];
    let evidence: EvidencePackage | undefined;
    let queryId: string | undefined;

    try {
      await streamQuery(
        {
          query: question,
          mode: "auto",
          jurisdiction: "AU",
          generate_answer: true,
          retrieval_only: false,
          patient_context: Object.keys(patient_context).length ? patient_context : null,
        },
        (event) => {
          if (controller.signal.aborted) return;
          switch (event.type) {
            case "meta":
              queryId = event.query_id;
              break;
            case "log":
              logs = [
                ...logs,
                {
                  id: crypto.randomUUID(),
                  stage: event.stage,
                  message: event.message,
                  event: typeof event.event === "string" ? event.event : undefined,
                  latency_ms: event.latency_ms,
                },
              ];
              patchAssistant(threadId, assistantId, { logs: [...logs] });
              break;
            case "thinking":
              thinking += event.text;
              patchAssistant(threadId, assistantId, { thinking });
              break;
            case "token":
              streamText += event.text;
              patchAssistant(threadId, assistantId, { streamText, text: streamText });
              break;
            case "evidence":
              evidence = event.evidence;
              patchAssistant(threadId, assistantId, {
                response: { query_id: queryId, evidence, synthesis: null },
              });
              break;
            case "synthesis":
              patchAssistant(threadId, assistantId, {
                streaming: false,
                response: evidence
                  ? { query_id: queryId, evidence, synthesis: event.synthesis }
                  : undefined,
                text: event.synthesis?.summary || streamText,
              });
              break;
            case "done":
              patchAssistant(threadId, assistantId, {
                streaming: false,
                response: event.response,
                text: event.response.synthesis?.summary || streamText,
                thinking: thinking || undefined,
                logs,
              });
              break;
            case "error":
              patchAssistant(threadId, assistantId, { streaming: false, error: event.detail });
              break;
            default:
              break;
          }
        },
        controller.signal,
      );
    } catch (err) {
      if (controller.signal.aborted) return;
      const hint = isNetworkError(err)
        ? "Is the API running at http://127.0.0.1:8000?"
        : undefined;
      patchAssistant(threadId, assistantId, {
        streaming: false,
        error: hint ? `${formatApiError(err)} — ${hint}` : formatApiError(err),
      });
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
        abortRef.current = null;
        inputRef.current?.focus();
      }
    }
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send();
    }
  };

  const Composer = (
    <div className="mx-auto w-full max-w-3xl px-4 pb-4 md:px-6">
      {showPatient ? (
        <div className="gpt-panel mb-3 p-4">
          <div className="mb-3 flex items-center justify-between">
            <p className="text-sm font-medium">Optional patient details</p>
            <button
              type="button"
              className="text-xs text-muted hover:text-text"
              onClick={() => setShowPatient(false)}
            >
              Hide
            </button>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {(
              [
                ["age", "Age / age range"],
                ["sex", "Sex"],
                ["conditions", "Conditions"],
                ["medicines", "Current medicines"],
                ["allergies", "Allergies"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="block text-xs text-muted">
                {label}
                <input
                  className="gpt-field mt-1"
                  value={patient[key]}
                  onChange={(e) => setPatientField(key, e.target.value)}
                  disabled={loading}
                />
              </label>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-faint">
            Do not enter names, addresses, Medicare numbers, or other identifiers.
          </p>
        </div>
      ) : null}

      <form className="gpt-composer p-3" onSubmit={send}>
        <textarea
          ref={inputRef}
          className="min-h-[52px] w-full resize-none bg-transparent px-2 py-1 text-[15px] leading-6 text-text placeholder:text-faint focus:outline-none"
          rows={2}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Ask anything about evidence, guidelines, or medicines…"
          disabled={loading}
          aria-label="Message"
        />
        <div className="mt-1 flex items-center justify-between gap-2 px-1">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              className="flex h-9 w-9 items-center justify-center rounded-full text-muted hover:bg-surface-hover hover:text-text"
              title="Optional patient details"
              onClick={() => {
                ensureActiveThread();
                setShowPatient((v) => !v);
              }}
            >
              <IconPlus />
            </button>
            <button
              type="button"
              className="gpt-chip"
              onClick={() => {
                ensureActiveThread();
                setShowPatient(true);
              }}
            >
              <IconUser className="h-3.5 w-3.5" />
              Patient
            </button>
          </div>
          <div className="flex items-center gap-2">
            <span className="hidden text-xs text-faint sm:inline">ClinTrace · MDWiki</span>
            <button
              type="submit"
              className="gpt-send"
              disabled={loading || !input.trim()}
              aria-label="Send"
            >
              <IconSend className="h-4 w-4" />
            </button>
          </div>
        </div>
      </form>
      <p className="mt-2 text-center text-[11px] text-faint">
        Educational evidence only · Not a doctor · Emergencies in Australia: 000
      </p>
    </div>
  );

  return (
    <div className="flex h-[100dvh] bg-bg text-text">
      {sidebarOpen ? (
        <aside className="gpt-sidebar border-r border-border/80">
          <div className="flex items-center justify-between px-3 py-3">
            <div className="flex items-center gap-2 px-1">
              <span className="text-sm font-semibold tracking-tight">ClinTrace</span>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                className="rounded-lg p-2 text-muted hover:bg-surface-hover hover:text-text"
                title="Search chats"
                onClick={() => document.getElementById("chat-search")?.focus()}
              >
                <IconSearch />
              </button>
              <button
                type="button"
                className="rounded-lg p-2 text-muted hover:bg-surface-hover hover:text-text"
                title="Close sidebar"
                onClick={() => setSidebarOpen(false)}
              >
                <IconSidebar />
              </button>
            </div>
          </div>

          <div className="px-2">
            <button
              type="button"
              onClick={newChat}
              className="flex w-full items-center gap-2 rounded-full border border-border px-3 py-2 text-sm hover:bg-surface-hover"
            >
              <IconEdit className="h-4 w-4" />
              New chat
            </button>
          </div>

          <div className="mt-3 px-2">
            <input
              id="chat-search"
              className="gpt-field rounded-lg"
              placeholder="Search chats"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="mt-4 flex-1 overflow-y-auto px-2 pb-3">
            <p className="px-2 pb-1 text-[11px] font-medium uppercase tracking-wide text-faint">
              Recents
            </p>
            {filtered.length === 0 ? (
              <p className="px-2 py-2 text-sm text-faint">No chats yet</p>
            ) : (
              filtered.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setActiveId(t.id)}
                  className={[
                    "mb-0.5 w-full truncate rounded-lg px-2.5 py-2 text-left text-sm",
                    t.id === activeId ? "bg-surface-hover text-text" : "text-muted hover:bg-surface-hover hover:text-text",
                  ].join(" ")}
                >
                  {t.title}
                </button>
              ))
            )}
          </div>

          <div className="border-t border-border px-3 py-3">
            <div className="flex items-center gap-2 rounded-lg px-1 py-1">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-surface-hover text-xs font-semibold">
                CT
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm">Local session</p>
                <p className="text-[11px] text-faint">Evidence assistant</p>
              </div>
            </div>
          </div>
        </aside>
      ) : (
        <div className="flex w-12 shrink-0 flex-col items-center gap-2 border-r border-border/80 bg-sidebar py-3">
          <button
            type="button"
            className="rounded-lg p-2 text-muted hover:bg-surface-hover hover:text-text"
            onClick={() => setSidebarOpen(true)}
            title="Open sidebar"
          >
            <IconSidebar />
          </button>
          <button
            type="button"
            className="rounded-lg p-2 text-muted hover:bg-surface-hover hover:text-text"
            onClick={newChat}
            title="New chat"
          >
            <IconEdit />
          </button>
        </div>
      )}

      <main className="relative flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 items-center justify-center px-4">
          <div className="inline-flex rounded-full border border-border bg-surface p-0.5 text-xs">
            <span className="rounded-full bg-surface-hover px-3 py-1.5 text-text">Chat</span>
            <span className="px-3 py-1.5 text-faint">Evidence</span>
          </div>
        </header>

        {messages.length === 0 ? (
          <div className="flex flex-1 flex-col items-center justify-center px-4 pb-8">
            <h1 className="mb-8 text-center text-3xl font-semibold tracking-tight md:text-4xl">
              What should we look up?
            </h1>
            <div className="w-full max-w-3xl">{Composer}</div>
            <div className="mt-2 w-full max-w-3xl space-y-1 px-4 md:px-6">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  className="block w-full rounded-xl px-3 py-2 text-left text-sm text-muted hover:bg-surface-hover hover:text-text"
                  onClick={() => void send(undefined, s)}
                  disabled={loading}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            <div className="flex-1 overflow-y-auto px-4 py-4 md:px-6">
              <div className="mx-auto max-w-3xl space-y-6">
                {messages.map((msg) => {
                  const evidence = msg.response ? allEvidence(msg.response) : [];
                  const lanes = msg.response?.evidence.lanes || {};
                  if (msg.role === "user") {
                    return (
                      <div key={msg.id} className="flex justify-end">
                        <div className="max-w-[85%] rounded-[22px] bg-user-bubble px-4 py-2.5 text-[15px] leading-6">
                          {msg.text}
                        </div>
                      </div>
                    );
                  }
                  return (
                    <div key={msg.id} className="max-w-full">
                      <div className="mb-2 flex items-center gap-2 text-xs text-faint">
                        <span className="font-medium text-muted">ClinTrace</span>
                        {msg.response ? (
                          <>
                            <span>·</span>
                            <span>{msg.response.evidence.mode}</span>
                            <span>·</span>
                            <span>{msg.response.evidence.jurisdiction}</span>
                            {lanes.background?.length ? (
                              <>
                                <span>·</span>
                                <span>MDWiki {lanes.background.length}</span>
                              </>
                            ) : null}
                            {msg.streaming ? (
                              <>
                                <span>·</span>
                                <span className="text-hazard">Streaming</span>
                              </>
                            ) : null}
                          </>
                        ) : msg.streaming ? (
                          <span>Searching sources…</span>
                        ) : null}
                      </div>
                      {msg.error ? (
                        <p className="text-[15px] text-hazard">{msg.error}</p>
                      ) : (
                        <>
                          <LogsPanel logs={msg.logs || []} openDefault={Boolean(msg.streaming)} />
                          <ThinkingPanel
                            text={msg.thinking || ""}
                            openDefault={Boolean(msg.streaming)}
                          />
                          <AnswerBody
                            synthesis={msg.response?.synthesis}
                            evidence={evidence}
                            streamText={msg.streamText}
                            streaming={msg.streaming}
                            onCite={(id) => {
                              setSelectedCitation(id);
                              document
                                .getElementById(`citation-${id}`)
                                ?.scrollIntoView({ behavior: "smooth", block: "nearest" });
                            }}
                          />
                          <SourcesPanel items={evidence} selectedId={selectedCitation} />
                        </>
                      )}
                    </div>
                  );
                })}
                <div ref={bottomRef} />
              </div>
            </div>
            {Composer}
          </>
        )}
      </main>
    </div>
  );
}
