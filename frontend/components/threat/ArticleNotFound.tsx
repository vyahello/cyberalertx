"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { strings } from "@/lib/i18n";
import { HTML_LANG, SUPPORTED_LOCALES, isLocale, type Locale } from "@/lib/types";

const ARTICLE_PATH = /^\/(en|ua)\/threat\/([0-9a-f]{16})\/?$/;

type State =
  | { kind: "checking" }
  | { kind: "other-edition"; other: Locale }
  | { kind: "missing" };

/**
 * The 404 page for article and section URLs (HTTP status 404, noindex).
 *
 * A route that calls `notFound()` answers 404 from the server, and Next.js
 * renders this boundary in the browser. It receives no route params, so it
 * reads the URL itself:
 *   * `/<locale>/threat/<id>`: asks the public API whether the story exists in
 *     the other edition and, if so, links to it with a clearly labelled button
 *     ("Read it in Ukrainian"). Otherwise: "Brief not found".
 *   * anything else: a plain "Page not found".
 * Always offers the way back to the edition's home page. It never redirects:
 * a missing translation is a missing page, not the other edition.
 */
export function ArticleNotFound() {
  const pathname = usePathname() || "/";
  const match = ARTICLE_PATH.exec(pathname);
  const seg = pathname.split("/")[1];
  const lang: Locale = match ? (match[1] as Locale) : isLocale(seg) ? seg : "en";
  const id = match ? match[2] : null;
  const [state, setState] = useState<State>(id ? { kind: "checking" } : { kind: "missing" });

  useEffect(() => {
    if (!id) return;
    const ctrl = new AbortController();
    fetch(`/posts/${id}`, { signal: ctrl.signal, headers: { Accept: "application/json" } })
      .then(async (res) => {
        if (!res.ok) return setState({ kind: "missing" });
        const post = (await res.json()) as { available_locales?: string[] };
        const other = SUPPORTED_LOCALES.find(
          (l) => l !== lang && (post.available_locales ?? []).includes(l),
        );
        setState(other ? { kind: "other-edition", other } : { kind: "missing" });
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setState({ kind: "missing" });
      });
    return () => ctrl.abort();
  }, [id, lang]);

  const s = strings(lang);
  const title =
    state.kind === "other-edition"
      ? s.detail_not_available_in_locale
      : id
        ? s.detail_not_found_title
        : s.page_not_found_title;
  const hint =
    state.kind === "other-edition"
      ? s.detail_not_available_hint
      : id
        ? s.detail_not_found_hint
        : s.page_not_found_hint;

  useEffect(() => {
    if (state.kind !== "checking") document.title = `${title} — CyberAlertX`;
  }, [state.kind, title]);

  return (
    <main className="page py-section" data-not-found={state.kind}>
      <div
        className="panel mx-auto max-w-2xl px-6 py-12 text-center sm:px-10"
        aria-busy={state.kind === "checking" ? "true" : undefined}
      >
        <h1 className="t-title text-ink">{state.kind === "checking" ? " " : title}</h1>
        <p className="mt-4 text-ink-muted">{state.kind === "checking" ? " " : hint}</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          {state.kind === "other-edition" && id && (
            <Link
              href={`/${state.other}/threat/${id}`}
              hrefLang={HTML_LANG[state.other]}
              prefetch={false}
              className="btn-primary"
              data-other-edition={state.other}
            >
              {s.detail_read_in[state.other]}
            </Link>
          )}
          <Link href={`/${lang}`} prefetch={false} className={state.kind === "other-edition" ? "btn-quiet" : "btn-primary"}>
            {s.detail_back_home}
          </Link>
        </div>
      </div>
    </main>
  );
}
