import { ArticleNotFound } from "@/components/threat/ArticleNotFound";

/** 404 for an article: unknown id, or no edition in this language. */
export default function ThreatNotFound() {
  return <ArticleNotFound />;
}
