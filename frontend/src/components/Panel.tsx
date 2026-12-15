import type { ReactNode } from "react";

interface PanelProps {
  title: ReactNode;
  /** Right side of the title bar (counts, controls). */
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
  testId?: string;
}

/** Bordered terminal pane with a compact title bar. */
export function Panel({ title, actions, children, className = "", bodyClassName = "", testId }: PanelProps) {
  return (
    <section
      data-testid={testId}
      className={`flex min-h-0 min-w-0 flex-col border border-border bg-surface ${className}`}
    >
      <header className="flex h-7 shrink-0 items-center justify-between gap-2 border-b border-border bg-surface-2 px-2">
        <h2 className="font-mono text-[11px] font-semibold uppercase tracking-wider text-accent">
          {title}
        </h2>
        {actions ? <div className="flex items-center gap-2 text-[11px] text-muted">{actions}</div> : null}
      </header>
      <div className={`relative min-h-0 flex-1 ${bodyClassName}`}>{children}</div>
    </section>
  );
}
