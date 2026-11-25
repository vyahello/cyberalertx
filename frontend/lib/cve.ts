import type { ThreatReference } from "@/lib/types";

/**
 * CVE links, decided in one place.
 *
 * The API's `cve_links` maps each CVE ID a post may link to its record page:
 * named in the source article and verified to have a public record (NVD, or
 * CVE.org while NVD catches up). Any other CVE ID is shown as text, never as a
 * link to a "CVE ID Not Found" page. No map (or no entry) means no link.
 */
export type CveLinks = Record<string, string> | undefined;

const CVE_ID = /\bCVE-\d{4}-\d{4,7}\b/i;
const RECORD_HOSTS = new Set(["nvd.nist.gov", "cve.org", "www.cve.org", "cveawg.mitre.org"]);

export function cveHref(id: string, links: CveLinks): string {
  const url = links?.[id.toUpperCase()] ?? "";
  return url.startsWith("https://nvd.nist.gov/vuln/detail/") || url.startsWith("https://www.cve.org/CVERecord?id=")
    ? url
    : "";
}

export const isCveRef = (r: ThreatReference) => r.type === "cve" || /^CVE-\d{4}-\d{4,7}$/i.test(r.label.trim());

function recordHost(url: string): boolean {
  try {
    return RECORD_HOSTS.has(new URL(url).hostname.toLowerCase());
  } catch {
    return false;
  }
}

/**
 * References as the page shows them. A CVE reference keeps its label and gets
 * the verified record link, or none (shown as an unlinked identifier). Any
 * other reference that points at an NVD or CVE.org record is kept only when
 * that record is verified. Everything else is unchanged.
 */
export function resolveRefs(refs: ThreatReference[] | undefined, links: CveLinks): ThreatReference[] {
  const out: ThreatReference[] = [];
  for (const r of refs ?? []) {
    if (!r.label?.trim()) continue;
    if (isCveRef(r)) {
      const id = CVE_ID.exec(r.label)?.[0];
      if (id) out.push({ ...r, url: cveHref(id, links) });
      continue;
    }
    if (r.url && recordHost(r.url)) {
      const id = CVE_ID.exec(`${r.url} ${r.label}`)?.[0];
      const url = id ? cveHref(id, links) : "";
      if (url) out.push({ ...r, url });
      continue;
    }
    if (r.url) out.push(r);
  }
  return out;
}
