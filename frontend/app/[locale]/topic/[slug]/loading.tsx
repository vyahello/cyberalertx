/**
 * Topic skeleton: section header, then the card list. Lives with the topic
 * route rather than above the whole locale: a loading boundary wraps every
 * page beneath it in Suspense, which makes Next.js stream the 200 shell
 * before the page can call notFound(), turning real 404s (an unknown or
 * untranslated article) into soft 404s. See app/[locale]/threat/[id]/page.tsx.
 */
export default function Loading() {
  return (
    <main aria-busy="true" aria-live="polite" className="page pt-6 sm:pt-10">
      <span className="sr-only">Loading…</span>
      <div className="space-y-4 border-b border-line pb-8">
        <div className="skeleton h-4 w-40" />
        <div className="skeleton h-12 w-2/3" />
        <div className="skeleton h-5 w-1/2" />
      </div>
      <div className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="space-y-3">
            <div className="skeleton aspect-video w-full" />
            <div className="skeleton h-4 w-24" />
            <div className="skeleton h-5 w-full" />
          </div>
        ))}
      </div>
    </main>
  );
}
