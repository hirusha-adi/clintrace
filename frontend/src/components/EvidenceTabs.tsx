import { useMemo, useState } from "react";
import type { EvidenceItem } from "../lib/types";
import { LANE_LABELS, laneTabGroup } from "../lib/types";
import { Badge } from "./Badge";

type TabKey = "guidelines" | "medicines" | "research" | "background";

const TAB_ORDER: TabKey[] = ["guidelines", "medicines", "research", "background"];

function laneLabelForItem(lanes: Record<string, EvidenceItem[]>, citationId: string): string {
  for (const [laneKey, items] of Object.entries(lanes)) {
    if (items.some((e) => e.citation_id === citationId)) {
      return LANE_LABELS[laneKey] ?? laneKey;
    }
  }
  return "Lane";
}

const TAB_LABELS: Record<TabKey, string> = {
  guidelines: "Guidelines",
  medicines: "Medicines",
  research: "Research",
  background: "Background",
};

interface EvidenceTabsProps {
  lanes: Record<string, EvidenceItem[]>;
  selectedCitationId?: string | null;
  onCitationSelect?: (citationId: string) => void;
}

function EvidenceCard({
  item,
  highlighted,
  onSelect,
}: {
  item: EvidenceItem;
  highlighted: boolean;
  onSelect?: (id: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const preview =
    item.passage.length > 280 && !expanded
      ? `${item.passage.slice(0, 280)}…`
      : item.passage;

  return (
    <article
      id={`citation-${item.citation_id}`}
      className={[
        "panel-muted p-3",
        highlighted ? "border-ink ring-1 ring-ink" : "",
        item.retracted || item.superseded ? "border-hazard" : "",
      ].join(" ")}
    >
      <header className="flex flex-wrap items-start gap-2">
        <button
          type="button"
          className="font-mono text-sm font-medium underline"
          onClick={() => onSelect?.(item.citation_id)}
        >
          [{item.citation_id}]
        </button>
        <Badge variant="tier" title="Authority tier">
          T{item.source_tier}
        </Badge>
        <Badge variant="jurisdiction">{item.jurisdiction}</Badge>
        {item.retracted ? <Badge variant="hazard">Retracted</Badge> : null}
        {item.superseded ? <Badge variant="hazard">Superseded</Badge> : null}
      </header>

      <h4 className="mt-2 text-sm font-semibold uppercase leading-snug">{item.title}</h4>
      <p className="label-rev mt-1">
        {item.source_name}
        {item.section ? ` · ${item.section}` : ""}
      </p>

      <dl className="mt-2 grid gap-1 font-mono text-[11px] opacity-80 sm:grid-cols-2">
        {item.publication_date ? (
          <div>
            <dt className="inline">Pub: </dt>
            <dd className="inline">{item.publication_date}</dd>
          </div>
        ) : null}
        {item.updated_date ? (
          <div>
            <dt className="inline">Updated: </dt>
            <dd className="inline">{item.updated_date}</dd>
          </div>
        ) : null}
        {item.retrieved_date ? (
          <div>
            <dt className="inline">Retrieved: </dt>
            <dd className="inline">{item.retrieved_date}</dd>
          </div>
        ) : null}
        {item.PMID ? (
          <div>
            <dt className="inline">PMID: </dt>
            <dd className="inline">{item.PMID}</dd>
          </div>
        ) : null}
      </dl>

      <p className="mt-3 whitespace-pre-wrap font-mono text-xs leading-relaxed">{preview}</p>

      {item.passage.length > 280 ? (
        <button
          type="button"
          className="mt-2 text-xs font-semibold uppercase underline"
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
        >
          {expanded ? "Collapse passage" : "Expand passage"}
        </button>
      ) : null}

      {item.source_url ? (
        <p className="mt-2">
          <a
            href={item.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="font-mono text-xs"
          >
            Open source
          </a>
        </p>
      ) : null}
    </article>
  );
}

export function EvidenceTabs({ lanes, selectedCitationId, onCitationSelect }: EvidenceTabsProps) {
  const grouped = useMemo(() => {
    const groups: Record<TabKey, EvidenceItem[]> = {
      guidelines: [],
      medicines: [],
      research: [],
      background: [],
    };
    for (const [laneKey, items] of Object.entries(lanes)) {
      const tab = laneTabGroup(laneKey);
      groups[tab].push(...items);
    }
    return groups;
  }, [lanes]);

  const availableTabs = TAB_ORDER.filter((t) => grouped[t].length > 0);
  const [activeTab, setActiveTab] = useState<TabKey>(availableTabs[0] ?? "guidelines");

  const currentTab = availableTabs.includes(activeTab) ? activeTab : (availableTabs[0] ?? "guidelines");
  const items = grouped[currentTab];

  if (availableTabs.length === 0) {
    return (
      <div className="panel-muted p-4">
        <p className="label-rev">[ EVIDENCE ]</p>
        <p className="mt-2 text-sm">No evidence items retrieved.</p>
      </div>
    );
  }

  return (
    <section aria-label="Evidence by category">
      <div className="flex flex-wrap border border-ink" role="tablist">
        {availableTabs.map((tab) => (
          <button
            key={tab}
            type="button"
            role="tab"
            aria-selected={currentTab === tab}
            className={[
              "border-r border-ink px-4 py-2 text-xs font-semibold uppercase tracking-wide last:border-r-0",
              currentTab === tab ? "bg-ink text-paper" : "bg-paper hover:opacity-80",
            ].join(" ")}
            onClick={() => setActiveTab(tab)}
          >
            {TAB_LABELS[tab]} ({grouped[tab].length})
          </button>
        ))}
      </div>

      <div className="mt-4 space-y-3" role="tabpanel">
        {items.map((item) => (
          <div key={item.citation_id}>
            <p className="label-rev mb-1">{laneLabelForItem(lanes, item.citation_id)}</p>
            <EvidenceCard
              item={item}
              highlighted={selectedCitationId === item.citation_id}
              onSelect={onCitationSelect}
            />
          </div>
        ))}
      </div>
    </section>
  );
}
