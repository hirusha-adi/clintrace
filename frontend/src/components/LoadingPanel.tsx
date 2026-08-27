interface LoadingPanelProps {
  label?: string;
}

export function LoadingPanel({ label = "Loading" }: LoadingPanelProps) {
  return (
    <div className="panel-muted p-6" role="status" aria-live="polite">
      <p className="label-rev">[ {label.toUpperCase()} ]</p>
      <p className="mt-2 font-mono text-sm">Awaiting response…</p>
    </div>
  );
}
