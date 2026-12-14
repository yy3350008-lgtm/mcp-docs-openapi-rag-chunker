"""Apify Actor entrypoint for MCP & RAG Documentation, Sitemap & OpenAPI Chunker."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from apify import Actor

from .billing import PPEBillingManager
from .chunker import (
    build_semantic_chunks,
    detect_source_type,
    extract_markdown_links,
    html_to_structured_markdown,
    normalize_url,
    openapi_to_sections,
    parse_sitemap_urls,
    split_markdown_by_headings,
)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; Apify-MCP-Docs-OpenAPI-RAG-Chunker/1.0; +https://apify.com/store)"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json,text/markdown,text/plain,application/xml;q=0.9,*/*;q=0.8",
}

SKIP_EXTENSIONS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".ico",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".mp4",
    ".mp3",
    ".woff",
    ".woff2",
    ".css",
    ".js",
)


def _derive_section_prefix(url: str, explicit_prefix: str) -> str:
    if explicit_prefix.strip():
        p = explicit_prefix.strip()
        return p if p.startswith("/") else f"/{p}"
    parsed = urlparse(url)
    parts = [seg for seg in parsed.path.split("/") if seg]
    if not parts:
        return "/"
    if parts[-1].endswith((".xml", ".txt", ".json", ".md", ".html")):
        parts = parts[:-1]
    if len(parts) >= 2:
        return "/" + "/".join(parts[:-1])
    return "/" + parts[0] if parts else "/"


async def main() -> None:
    async with Actor:
        billing = PPEBillingManager("ponderable_zeitgeist/mcp-docs-openapi-rag-chunker")
        actor_input: dict[str, Any] = await Actor.get_input() or {}
        raw_urls = actor_input.get("startUrls") or [
            {"url": "https://docs.apify.com/platform/actors"}
        ]
        follow_links = bool(actor_input.get("followSameSectionLinks", True))
        auto_discover = bool(actor_input.get("autoDiscoverEcosystemFiles", True))
        max_pages = max(1, min(200, int(actor_input.get("maxPages", 4))))
        chunk_max_tokens = max(100, min(2000, int(actor_input.get("chunkMaxTokens", 450))))
        chunk_overlap_tokens = max(0, min(400, int(actor_input.get("chunkOverlapTokens", 50))))
        explicit_prefix = str(actor_input.get("pathPrefixFilter") or "").strip()
        include_mcp = bool(actor_input.get("includeMcpResourceEnvelope", True))

        proxy_cfg_input = actor_input.get("proxyConfiguration")
        proxy_url: str | None = None
        if isinstance(proxy_cfg_input, dict) and (
            proxy_cfg_input.get("useApifyProxy") or proxy_cfg_input.get("proxyUrls")
        ):
            proxy_cfg = await Actor.create_proxy_configuration(actor_proxy_input=proxy_cfg_input)
            if proxy_cfg:
                proxy_url = await proxy_cfg.new_url()

        queue: deque[tuple[str, str]] = deque()
        queued_or_seen: set[str] = set()
        probed_origins: set[str] = set()

        for entry in raw_urls:
            u = entry.get("url") if isinstance(entry, dict) else str(entry)
            norm = normalize_url(u or "")
            if not norm or norm in queued_or_seen:
                continue
            sec_prefix = _derive_section_prefix(norm, explicit_prefix)
            queue.append((norm, sec_prefix))
            queued_or_seen.add(norm)

            parsed = urlparse(norm)
            origin = f"{parsed.scheme}://{parsed.netloc}"
            if auto_discover and origin not in probed_origins:
                probed_origins.add(origin)
                for eco_path in ("/llms.txt", "/openapi.json"):
                    eco_url = normalize_url(origin + eco_path)
                    if eco_url and eco_url not in queued_or_seen:
                        queue.append((eco_url, sec_prefix))
                        queued_or_seen.add(eco_url)

        client_kwargs: dict[str, Any] = {
            "headers": DEFAULT_HEADERS,
            "follow_redirects": True,
            "timeout": httpx.Timeout(20.0, connect=10.0),
        }
        if proxy_url:
            client_kwargs["proxy"] = proxy_url

        pages_processed = 0
        total_chunks_pushed = 0
        total_tokens = 0
        bundle_parts: list[str] = []
        processed_sources: list[dict[str, Any]] = []

        async with httpx.AsyncClient(**client_kwargs) as client:
            while queue and pages_processed < max_pages and not billing.budget_limit_reached:
                current_url, section_prefix = queue.popleft()
                is_probe = current_url.endswith(("/llms.txt", "/openapi.json")) and len(processed_sources) > 0

                try:
                    resp = await client.get(current_url)
                except Exception as exc:
                    if not is_probe:
                        Actor.log.warning(f"Failed to fetch {current_url}: {exc}")
                    continue

                if resp.status_code >= 400:
                    if not is_probe:
                        Actor.log.warning(f"Skipping {current_url} (HTTP {resp.status_code})")
                    continue

                final_url = normalize_url(str(resp.url)) or current_url
                content_type = resp.headers.get("content-type", "")
                body_text = resp.text

                if current_url.endswith("/openapi.json") and "json" not in content_type.lower() and not body_text.lstrip().startswith("{"):
                    continue
                if current_url.endswith("/llms.txt") and "<html" in body_text[:500].lower():
                    continue

                source_type = detect_source_type(final_url, content_type, body_text)
                Actor.log.info(f"[{pages_processed + 1}/{max_pages}] Parsing {final_url} as {source_type}")

                if source_type == "sitemap_xml":
                    host = urlparse(final_url).netloc
                    sitemap_links = parse_sitemap_urls(body_text, host_filter=host, path_prefix=explicit_prefix)
                    added = 0
                    for link in sitemap_links:
                        if link not in queued_or_seen and not link.lower().endswith(SKIP_EXTENSIONS):
                            queue.appendleft((link, _derive_section_prefix(link, explicit_prefix)))
                            queued_or_seen.add(link)
                            added += 1
                            if len(queued_or_seen) >= max_pages * 4:
                                break
                    Actor.log.info(f"Discovered {len(sitemap_links)} URLs in sitemap ({added} queued)")
                    continue

                discovered_links: list[str] = []
                if source_type == "openapi_json":
                    page_title, sections = openapi_to_sections(body_text, final_url)
                elif source_type in ("llms_txt", "markdown_doc"):
                    first_heading = next(
                        (ln.lstrip("# ").strip() for ln in body_text.splitlines() if ln.strip().startswith("# ")),
                        urlparse(final_url).path.strip("/") or "LLMs Context",
                    )
                    page_title = first_heading
                    sections = split_markdown_by_headings(body_text, page_title)
                    discovered_links = extract_markdown_links(body_text, final_url)
                else:
                    page_title, md_text, discovered_links = html_to_structured_markdown(body_text, final_url)
                    sections = split_markdown_by_headings(md_text, page_title)

                chunks = build_semantic_chunks(
                    source_url=final_url,
                    source_type=source_type,
                    page_title=page_title,
                    sections=sections,
                    chunk_max_tokens=chunk_max_tokens,
                    chunk_overlap_tokens=chunk_overlap_tokens,
                    include_mcp_envelope=include_mcp,
                )

                if not chunks:
                    continue

                if source_type == "openapi_json":
                    if not await billing.charge_event("openapi-spec-parsed", count=1, idempotency_key=f"oas:{final_url}"):
                        break

                accepted_chunks: list[dict[str, Any]] = []
                for ch in chunks:
                    cid = str(ch.get("chunkId") or len(accepted_chunks))
                    can_cont = await billing.charge_event("semantic-rag-chunk", count=1, idempotency_key=f"chk:{cid}")
                    accepted_chunks.append(ch)
                    if not can_cont:
                        break

                if not accepted_chunks:
                    break

                await Actor.push_data(accepted_chunks)
                pages_processed += 1
                page_tok = sum(c["estimatedTokens"] for c in accepted_chunks)
                total_chunks_pushed += len(accepted_chunks)
                total_tokens += page_tok

                processed_sources.append(
                    {
                        "url": final_url,
                        "sourceType": source_type,
                        "pageTitle": page_title,
                        "chunks": len(accepted_chunks),
                        "estimatedTokens": page_tok,
                    }
                )
                bundle_parts.append(
                    f"<!-- SOURCE: {final_url} ({source_type}) -->\n"
                    + "\n\n".join(c["contentMarkdown"] for c in accepted_chunks)
                )

                if follow_links and pages_processed < max_pages and not billing.budget_limit_reached:
                    base_host = urlparse(final_url).netloc.lower()
                    for link in discovered_links:
                        if link in queued_or_seen:
                            continue
                        lp = urlparse(link)
                        if lp.netloc.lower() != base_host:
                            continue
                        if lp.path.lower().endswith(SKIP_EXTENSIONS):
                            continue
                        if section_prefix and section_prefix != "/" and not lp.path.startswith(section_prefix):
                            continue
                        queued_or_seen.add(link)
                        queue.appendleft((link, section_prefix))

        if bundle_parts and not billing.budget_limit_reached:
            await billing.charge_event("context-bundle-compiled", count=1, idempotency_key="bundle:final")

        bill_summary = await billing.flush_telemetry()
        summary = {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "pagesProcessed": pages_processed,
            "totalChunks": total_chunks_pushed,
            "totalEstimatedTokens": total_tokens,
            "chunkMaxTokens": chunk_max_tokens,
            "chunkOverlapTokens": chunk_overlap_tokens,
            "billing": bill_summary,
            "sources": processed_sources,
        }
        await Actor.set_value("RUN_SUMMARY.json", summary)
        await Actor.set_value(
            "LLMS_CONTEXT_BUNDLE.md",
            "\n\n---\n\n".join(bundle_parts),
            content_type="text/markdown; charset=utf-8",
        )
        Actor.log.info(
            f"Completed: {pages_processed} pages/specs -> {total_chunks_pushed} semantic MCP/RAG chunks "
            f"({total_tokens} est. tokens) [{bill_summary['billingMode']}]."
        )
