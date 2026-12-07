export function RecordSkeleton({ rows = 2 }: { rows?: number }) {
  const block = "border-line bg-surface animate-pulse rounded-md border";
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Daten werden geladen">
      <div className={`${block} h-28`} />
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="grid gap-3 lg:grid-cols-3">
          <div className={`${block} h-56`} />
          <div className={`${block} h-56`} />
          <div className={`${block} h-56`} />
        </div>
      ))}
    </div>
  );
}
