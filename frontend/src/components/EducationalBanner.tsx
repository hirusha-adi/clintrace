const TAGLINE =
  "Citation-first medical evidence assistant for education and decision support.";

export function EducationalBanner() {
  return (
    <aside
      className="border-b border-ink bg-ink text-paper"
      role="note"
      aria-label="Educational use notice"
    >
      <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 text-xs">
        <span className="label-rev text-paper/70">[ EDUCATIONAL USE ]</span>
        <p className="font-mono text-[11px] leading-snug">
          {TAGLINE} Not a diagnostic engine. Verify all evidence against primary sources.
        </p>
      </div>
    </aside>
  );
}

export { TAGLINE };
