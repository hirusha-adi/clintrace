import type { ReactNode } from "react";

interface CitationLinkProps {
  citationId: string;
  documentId?: string;
  onSelect?: (citationId: string) => void;
}

export function CitationLink({ citationId, onSelect }: CitationLinkProps) {
  const label = `[${citationId}]`;

  if (onSelect) {
    return (
      <button
        type="button"
        className="font-mono text-sm underline underline-offset-2 hover:opacity-80"
        onClick={() => onSelect(citationId)}
        aria-label={`Jump to citation ${citationId}`}
      >
        {label}
      </button>
    );
  }

  return <span className="font-mono text-sm">{label}</span>;
}

export function renderTextWithCitations(
  text: string,
  citationMap: Map<string, string>,
  onSelect?: (citationId: string) => void,
): ReactNode[] {
  const parts = text.split(/(\[[Ss]\d+\])/g);
  return parts.map((part, index) => {
    const match = part.match(/^\[([Ss]\d+)\]$/);
    if (!match) {
      return <span key={index}>{part}</span>;
    }
    const citationId = match[1].toUpperCase().startsWith("S")
      ? match[1].replace(/^s/i, "S")
      : match[1];
    const documentId = citationMap.get(citationId);
    return (
      <CitationLink
        key={`${citationId}-${index}`}
        citationId={citationId}
        documentId={documentId}
        onSelect={onSelect}
      />
    );
  });
}
