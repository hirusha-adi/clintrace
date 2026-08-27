import { NavLink, Outlet } from "react-router-dom";
import { EducationalBanner, TAGLINE } from "./EducationalBanner";

const NAV_ITEMS = [
  { to: "/", label: "Evidence", end: true },
  { to: "/sources", label: "Sources", end: false },
  { to: "/data", label: "Data", end: false },
  { to: "/evaluation", label: "Evaluation", end: false },
  { to: "/settings", label: "Settings", end: false },
  { to: "/attribution", label: "Attribution", end: false },
] as const;

function NavLinks({ mobile }: { mobile?: boolean }) {
  return (
    <nav
      className={mobile ? "flex flex-wrap gap-1 border-t border-ink px-4 py-2" : "flex flex-col gap-0"}
      aria-label="Main navigation"
    >
      {NAV_ITEMS.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) =>
            [
              mobile ? "px-2 py-1 text-xs" : "border-b border-border-muted px-4 py-3 text-sm",
              "font-semibold uppercase tracking-wide no-underline transition-opacity hover:opacity-80",
              isActive ? "bg-ink text-paper" : "text-ink",
            ].join(" ")
          }
        >
          {item.label}
        </NavLink>
      ))}
    </nav>
  );
}

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col">
      <EducationalBanner />

      <header className="border-b border-ink lg:hidden">
        <div className="flex items-baseline justify-between px-4 py-3">
          <div>
            <h1 className="text-2xl font-extrabold uppercase tracking-tight">ClinTrace</h1>
            <p className="mt-1 max-w-md font-mono text-[10px] leading-snug opacity-70">{TAGLINE}</p>
          </div>
        </div>
        <NavLinks mobile />
      </header>

      <div className="flex flex-1">
        <aside className="hidden w-56 shrink-0 border-r border-ink lg:block">
          <div className="border-b border-ink px-4 py-5">
            <p className="text-3xl font-extrabold uppercase leading-none tracking-tight">ClinTrace</p>
            <p className="label-rev mt-3">[ EVIDENCE ]</p>
            <p className="mt-2 font-mono text-[10px] leading-snug opacity-70">{TAGLINE}</p>
          </div>
          <NavLinks />
        </aside>

        <main className="min-w-0 flex-1">
          <div className="mx-auto max-w-[1400px] p-4 md:p-6">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
