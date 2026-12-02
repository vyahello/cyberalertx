# Google Search Console and Bing Webmaster Tools

These steps need the site owner's own Google and Microsoft accounts and access
to the DNS of `cyberalertx.com`. Nothing here has been done on the owner's
behalf: no verification token was created and no DNS record was changed.

The site already provides what both tools need:

- **Sitemap.** `https://cyberalertx.com/sitemap.xml` lists every published
  article edition in the archive, plus both edition homes and the eight topic
  pages. It is served from the last copy that passed validation, and answers
  503 (not an empty sitemap) only if none was ever built.
- **robots.txt.** `https://cyberalertx.com/robots.txt` names the sitemap
  (`Sitemap: https://cyberalertx.com/sitemap.xml`).

## Google Search Console: domain property

A domain property covers `https://`, `http://`, `www.` and every path in one
property. Verification is by a DNS TXT record.

1. Open <https://search.google.com/search-console>, signed in with the Google
   account that should own the property.
2. **Add property** → **Domain** → enter `cyberalertx.com` → **Continue**.
3. Google shows a TXT record of the form `google-site-verification=…`. Copy it
   exactly. It is generated for your account; it cannot be prepared in advance.
4. At your DNS provider (Cloudflare, since the site is proxied by it), add a
   **TXT** record:
   - **Name / host:** `@` (the apex, `cyberalertx.com`)
   - **Content:** the full `google-site-verification=…` value
   - **TTL:** Auto

   Leave the existing records alone; the TXT record is added next to them.
5. Back in Search Console, choose **Verify**. DNS changes usually appear within
   minutes, sometimes up to a day. If verification fails, wait and retry: do
   not create a second record.
6. Keep the TXT record permanently. Google re-checks it, and removing it
   unverifies the property.

### Submit the sitemap

1. In the new property, open **Indexing → Sitemaps**.
2. Under **Add a new sitemap**, enter `sitemap.xml` (the full URL is
   `https://cyberalertx.com/sitemap.xml`) → **Submit**.
3. The status should read **Success** within a day, with "Discovered pages"
   close to the sitemap's URL count (on 2 Dec 2026, about 5,200).
4. Optional: in **URL Inspection**, enter one article URL from each edition,
   then choose **Request indexing**.

What to watch for the next six to eight weeks, in Experiment A of the growth
baseline:

- **Indexing → Pages:** indexed versus not indexed. The missing-locale URLs
  now return 404, so they should appear under "Not found (404)" and then drop
  out.
- **Performance:** impressions and clicks, by query and by country (Ukraine
  for the UA edition).
- **Settings → Crawl stats:** Googlebot requests per day.

## Bing Webmaster Tools

Bing can import a verified Google Search Console property, which is the fastest
route once Google is verified.

1. Open <https://www.bing.com/webmasters>, signed in with a Microsoft account.
2. **Add a site** → choose **Import from Google Search Console**, authorize
   read access, and select `cyberalertx.com`. The site and its sitemap are
   imported and verified.

Without Google, or to verify it directly:

1. **Add a site** → enter `https://cyberalertx.com/` → **Add**.
2. Choose **DNS verification**. Bing shows a **CNAME** record: a host of the
   form `<code>.cyberalertx.com` pointing to `verify.bing.com`.
3. Add that CNAME at the DNS provider. In Cloudflare, set the record to
   **DNS only** (grey cloud), not proxied: verification needs the raw CNAME.
4. **Verify**, and keep the record.

### Submit the sitemap

1. **Sitemaps** → **Submit sitemap** → `https://cyberalertx.com/sitemap.xml`.
2. Optional: **URL Submission** lets you submit up to the daily quota of
   article URLs directly.

Bing also reads the `Sitemap:` line in `robots.txt`, so it will find the
sitemap on its own; submitting it gives a status report.

## Checking what the site serves

From the server, using the API's own view and with nothing cached:

```
curl -s http://127.0.0.1:8000/seo/sitemap/status | python3 -m json.tool
curl -sI https://cyberalertx.com/sitemap.xml | grep -i 'x-sitemap\|content-type\|cache-control'
```

`status` shows the stored copy's URL counts, its age and the last build
attempt, with the reason if it was refused. A refused build (an incomplete
inventory, invalid XML or a sudden drop) keeps serving the previous copy.
`docs/operations/OPERATIONS.md` ("Sitemap") has the operator commands.
