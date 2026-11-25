/**
 * Homepage skeleton: the same frame as the page (masthead, lead story with
 * its illustration, the significant-stories rail, then cards), so nothing
 * jumps when data lands.
 */
export default function Loading() {
  return (
    <main aria-busy="true" aria-live="polite" className="page pt-6 sm:pt-10">
      <span className="sr-only">Loading…</span>
      <div className="grid gap-6 border-b border-line pb-8 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          <div className="skeleton h-12 w-3/4" />
          <div className="skeleton h-5 w-2/3" />
        </div>
        <div className="skeleton h-16 lg:col-span-5" />
      </div>
      <div className="mt-8 grid gap-10 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-8">
          <div className="skeleton aspect-[40/21] w-full" />
          <div className="skeleton h-9 w-5/6" />
          <div className="skeleton h-5 w-2/3" />
        </div>
        <div className="space-y-5 lg:col-span-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="grid grid-cols-[minmax(0,1fr)_6rem] gap-4">
              <div className="space-y-2">
                <div className="skeleton h-4 w-24" />
                <div className="skeleton h-5 w-full" />
              </div>
              <div className="skeleton aspect-video" />
            </div>
          ))}
        </div>
      </div>
    </main>
  );
}
