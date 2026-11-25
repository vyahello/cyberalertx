/** Article skeleton: header, illustration, then text beside "At a glance". */
export default function Loading() {
  return (
    <main aria-busy="true" aria-live="polite" className="page pt-5 sm:pt-8">
      <span className="sr-only">Loading…</span>
      <div className="skeleton h-4 w-48" />
      <div className="mt-6 max-w-[56rem] space-y-4">
        <div className="skeleton h-6 w-64" />
        <div className="skeleton h-12 w-full" />
        <div className="skeleton h-12 w-2/3" />
        <div className="skeleton h-5 w-3/4" />
      </div>
      <div className="skeleton mt-8 aspect-video w-full" />
      <div className="mt-12 grid gap-12 lg:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="space-y-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="skeleton h-5 w-full" />
          ))}
        </div>
        <div className="skeleton h-80" />
      </div>
    </main>
  );
}
