/**
 * Root of the `@switcher` parallel route: a box-less wrapper
 * (`display: contents`) that leaves the header's layout unchanged.
 *
 * Why it exists: navigating from one article to another changes two
 * segments, the page and this slot. Next.js gives the scroll-to-top to the
 * first changed segment in document order, which is this slot inside the
 * sticky header. It is always on screen, so Next decided the new page was
 * already in view and kept the old scroll position: a reader who tapped a
 * related story at the bottom of an article landed at the bottom of the
 * next one. Next skips an element without a box, and with no sibling after
 * it (the header wraps the slot on its own) it leaves the scroll to the
 * article page, which scrolls to the top.
 */
export function SwitcherSlot({ children }: { children: React.ReactNode }) {
  return (
    <div className="contents" data-testid="switcher-slot">
      {children}
    </div>
  );
}
