export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 p-8">
      <h1 className="font-mono text-3xl font-semibold tracking-tight">
        Fin<span className="text-accent">Ally</span>
      </h1>
      <p className="text-muted">AI trading workstation — coming online.</p>
      <div className="flex gap-2 text-xs font-mono">
        <span className="rounded border border-border bg-surface px-2 py-1 text-primary">
          market data
        </span>
        <span className="rounded border border-border bg-surface px-2 py-1 text-secondary">
          portfolio
        </span>
        <span className="rounded border border-border bg-surface px-2 py-1 text-accent">
          ai chat
        </span>
      </div>
    </main>
  );
}
