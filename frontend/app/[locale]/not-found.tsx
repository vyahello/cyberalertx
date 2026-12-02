import { ArticleNotFound } from "@/components/threat/ArticleNotFound";

/** 404 inside an edition (e.g. an unknown topic or a malformed article id). */
export default function EditionNotFound() {
  return <ArticleNotFound />;
}
