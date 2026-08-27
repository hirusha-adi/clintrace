interface ErrorPanelProps {
  title?: string;
  message: string;
  hint?: string;
}

export function ErrorPanel({ title = "Error", message, hint }: ErrorPanelProps) {
  return (
    <div
      className="border border-hazard bg-paper p-4"
      role="alert"
      aria-live="assertive"
    >
      <p className="label-rev text-hazard">[ {title.toUpperCase()} ]</p>
      <p className="mt-2 font-mono text-sm">{message}</p>
      {hint ? <p className="mt-2 text-sm opacity-70">{hint}</p> : null}
    </div>
  );
}
