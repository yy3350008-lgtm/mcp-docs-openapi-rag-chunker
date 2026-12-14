"""Core multi-format parser (HTML Docs, llms.txt, Sitemap XML, OpenAPI JSON) and semantic RAG/MCP chunker."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup, Tag

NOISE_TAGS = {
    "script",
    "style",
    "noscript",
    "svg",
    "iframe",
    "nav",
    "footer",
    "header",
    "aside",
    "form",
    "button",
}

NOISE_SELECTORS = [
    "[role='navigation']",
    "[role='banner']",
    "[role='contentinfo']",
    ".navbar",
    ".sidebar",
    ".menu",
    ".toc",
    ".table-of-contents",
    ".breadcrumbs",
    ".pagination-nav",
    ".theme-doc-sidebar-container",
    ".theme-doc-toc-desktop",
    ".theme-doc-footer",
    ".cookie-banner",
    "#cookie-banner",
]

CODE_LANG_RE = re.compile(r"(?:language|lang)-([a-zA-Z0-9_+#-]+)")
FENCE_BLOCK_RE = re.compile(r"```([a-zA-Z0-9_+#-]*)\n.*?```", re.DOTALL)
MD_LINK_RE = re.compile(r"\[[^\]]+\]\((https?://[^\s)]+)\)")


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    chars_est = max(1, (len(text) + 3) // 4)
    words_est = int(len(text.split()) * 1.35)
    return max(chars_est, words_est)


def normalize_url(url: str) -> str:
    clean, _ = urldefrag(url.strip())
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{parsed.scheme}://{parsed.netloc}{path}{query}"


def make_slug(url: str) -> str:
    parsed = urlparse(url)
    raw = parsed.path.strip("/") or "index"
    slug = re.sub(r"[^a-zA-Z0-9/-]+", "-", raw).strip("-").replace("/", "-")
    return slug[:80] or "index"


def detect_source_type(url: str, content_type: str, body: str) -> str:
    lower_url = url.lower()
    ct = (content_type or "").lower()
    stripped = body.lstrip()[:400]

    if lower_url.endswith((".xml", "/sitemap.xml")) or "xml" in ct or stripped.startswith("<?xml") or "<urlset" in stripped or "<sitemapindex" in stripped:
        if "<urlset" in body[:2000] or "<sitemapindex" in body[:2000]:
            return "sitemap_xml"

    if "json" in ct or lower_url.endswith((".json", "/openapi", "/swagger")) or stripped.startswith("{"):
        try:
            data = json.loads(body)
            if isinstance(data, dict) and ("openapi" in data or "swagger" in data) and "paths" in data:
                return "openapi_json"
        except Exception:
            pass

    if lower_url.endswith(("llms.txt", "llms-full.txt")):
        return "llms_txt"
    if lower_url.endswith((".md", ".mdx")) or "text/markdown" in ct or ("text/plain" in ct and not stripped.lower().startswith("<!doctype") and "<html" not in stripped.lower()):
        return "markdown_doc"

    return "html_docs"


def parse_sitemap_urls(xml_text: str, host_filter: str = "", path_prefix: str = "") -> list[str]:
    soup = BeautifulSoup(xml_text, "xml")
    discovered: list[str] = []
    for loc in soup.find_all("loc"):
        u = normalize_url(loc.get_text(strip=True))
        if not u:
            continue
        parsed = urlparse(u)
        if host_filter and parsed.netloc.lower() != host_filter.lower():
            continue
        if path_prefix and not parsed.path.startswith(path_prefix):
            continue
        if u not in discovered:
            discovered.append(u)
    return discovered


def _table_to_gfm(table: Tag) -> str:
    rows: list[list[str]] = []
    for tr in table.find_all("tr"):
        cells = [
            re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).replace("|", "\\|")
            for cell in tr.find_all(["th", "td"])
        ]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    col_count = max(len(r) for r in rows)
    norm_rows = [r + [""] * (col_count - len(r)) for r in rows]
    header = "| " + " | ".join(norm_rows[0]) + " |"
    sep = "| " + " | ".join(["---"] * col_count) + " |"
    body = ["| " + " | ".join(r) + " |" for r in norm_rows[1:]]
    return "\n".join([header, sep, *body])


def _extract_code_lang(tag: Tag) -> str:
    classes: list[str] = []
    for candidate in [tag, tag.find("code")]:
        if isinstance(candidate, Tag):
            cls = candidate.get("class") or []
            if isinstance(cls, list):
                classes.extend(cls)
            elif isinstance(cls, str):
                classes.append(cls)
            data_lang = candidate.get("data-language") or candidate.get("data-lang")
            if isinstance(data_lang, str) and data_lang.strip():
                return data_lang.strip().lower()
    for c in classes:
        m = CODE_LANG_RE.search(c)
        if m:
            return m.group(1).lower()
    return ""


def html_to_structured_markdown(html: str, base_url: str) -> tuple[str, str, list[str]]:
    soup = BeautifulSoup(html, "lxml")

    page_title = ""
    if soup.title and soup.title.string:
        page_title = re.sub(r"\s+", " ", soup.title.string).strip()

    # Discover links before stripping DOM elements, scoped to main/article if present
    main_root = (
        soup.find("main")
        or soup.find("article")
        or soup.find(attrs={"role": "main"})
        or soup.body
        or soup
    )

    discovered_links: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        full = normalize_url(urljoin(base_url, href))
        if full and full not in discovered_links:
            discovered_links.append(full)

    # Clean noise inside main_root
    for selector in NOISE_SELECTORS:
        for bad in main_root.select(selector):
            bad.decompose()
    for tag_name in NOISE_TAGS:
        for bad in main_root.find_all(tag_name):
            bad.decompose()

    if not page_title:
        h1 = main_root.find("h1")
        page_title = h1.get_text(" ", strip=True) if h1 else urlparse(base_url).path

    # Convert special blocks into clean Markdown markers
    lines: list[str] = []
    seen_ids: set[int] = set()

    def walk(node: Tag) -> None:
        for child in node.children:
            if not isinstance(child, Tag):
                continue
            if id(child) in seen_ids:
                continue
            name = child.name.lower()

            if name in ("h1", "h2", "h3", "h4"):
                seen_ids.add(id(child))
                level = int(name[1])
                txt = re.sub(r"\s+", " ", child.get_text(" ", strip=True)).strip("# ¶")
                if txt:
                    lines.append(f"\n{'#' * level} {txt}\n")
            elif name == "pre":
                seen_ids.add(id(child))
                lang = _extract_code_lang(child)
                code_text = child.get_text().strip("\r\n")
                if code_text:
                    lines.append(f"\n```{lang}\n{code_text}\n```\n")
            elif name == "table":
                seen_ids.add(id(child))
                md_table = _table_to_gfm(child)
                if md_table:
                    lines.append(f"\n{md_table}\n")
            elif name in ("ul", "ol"):
                seen_ids.add(id(child))
                ordered = name == "ol"
                items: list[str] = []
                for idx, li in enumerate(child.find_all("li", recursive=False), start=1):
                    txt = re.sub(r"\s+", " ", li.get_text(" ", strip=True))
                    if txt:
                        prefix = f"{idx}." if ordered else "-"
                        items.append(f"{prefix} {txt}")
                if items:
                    lines.append("\n" + "\n".join(items) + "\n")
            elif name in ("p", "blockquote"):
                seen_ids.add(id(child))
                # Preserve inline code inside paragraphs
                for code_el in child.find_all("code"):
                    code_txt = code_el.get_text(strip=True)
                    if code_txt:
                        code_el.replace_with(f"`{code_txt}`")
                txt = re.sub(r"\s+", " ", child.get_text(" ", strip=True))
                if txt:
                    if name == "blockquote":
                        lines.append(f"\n> {txt}\n")
                    else:
                        lines.append(f"\n{txt}\n")
            else:
                walk(child)

    walk(main_root)
    markdown = "\n".join(lines)
    markdown = re.sub(r"\n{3,}", "\n\n", markdown).strip()

    if len(markdown) < 80:
        fallback = re.sub(r"\s+", " ", main_root.get_text(" ", strip=True))
        if fallback:
            markdown = f"# {page_title}\n\n{fallback}"

    return page_title or "Documentation", markdown, discovered_links


def openapi_to_sections(spec_text: str, source_url: str) -> tuple[str, list[tuple[list[str], str]]]:
    data = json.loads(spec_text)
    info = data.get("info") or {}
    api_title = info.get("title") or "OpenAPI Specification"
    version = info.get("version") or ""
    full_title = f"{api_title} (v{version})" if version else api_title

    sections: list[tuple[list[str], str]] = []
    servers = [s.get("url", "") for s in (data.get("servers") or []) if isinstance(s, dict) and s.get("url")]
    overview_lines = [f"API Title: **{full_title}**", f"Spec Source: {source_url}"]
    if info.get("description"):
        overview_lines.append(str(info["description"]).strip())
    if servers:
        overview_lines.append("Base Servers:\n" + "\n".join(f"- `{u}`" for u in servers))
    sections.append(([full_title, "Overview"], "\n\n".join(overview_lines)))

    paths: dict[str, Any] = data.get("paths") or {}
    http_methods = ("get", "post", "put", "patch", "delete", "options", "head")
    for path_key, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        for method in http_methods:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            tag_list = op.get("tags") or ["Endpoints"]
            primary_tag = str(tag_list[0])
            endpoint_heading = f"{method.upper()} {path_key}"
            body_parts = [f"### `{endpoint_heading}`"]
            if op.get("summary"):
                body_parts.append(f"**Summary:** {op['summary']}")
            if op.get("operationId"):
                body_parts.append(f"**Operation ID:** `{op['operationId']}`")
            if op.get("description"):
                body_parts.append(str(op["description"]).strip())

            params = op.get("parameters") or path_item.get("parameters") or []
            if params and isinstance(params, list):
                p_rows = ["| Name | In | Required | Type | Description |", "| --- | --- | --- | --- | --- |"]
                for p in params[:25]:
                    if not isinstance(p, dict):
                        continue
                    schema = p.get("schema") or {}
                    p_type = schema.get("type") or p.get("type") or "string"
                    desc = str(p.get("description") or "").replace("\n", " ").replace("|", "\\|")[:120]
                    p_rows.append(
                        f"| `{p.get('name', '')}` | {p.get('in', '')} | {bool(p.get('required'))} | `{p_type}` | {desc} |"
                    )
                body_parts.append("\n".join(p_rows))

            req_body = op.get("requestBody")
            if isinstance(req_body, dict):
                content_map = req_body.get("content") or {}
                media_types = ", ".join(f"`{k}`" for k in content_map.keys())
                if media_types:
                    body_parts.append(f"**Request Body Media Types:** {media_types}")

            responses = op.get("responses")
            if isinstance(responses, dict) and responses:
                resp_lines = ["**Responses:**"]
                for code, r_obj in list(responses.items())[:10]:
                    r_desc = r_obj.get("description", "") if isinstance(r_obj, dict) else ""
                    resp_lines.append(f"- `{code}`: {r_desc}")
                body_parts.append("\n".join(resp_lines))

            sections.append(([full_title, primary_tag, endpoint_heading], "\n\n".join(body_parts)))

    return full_title, sections


def split_markdown_by_headings(markdown: str, page_title: str) -> list[tuple[list[str], str]]:
    """Split Markdown into (heading_path, section_body) while ignoring `#` inside fenced code blocks."""
    heading_stack: list[tuple[int, str]] = [(1, page_title)]
    sections: list[tuple[list[str], str]] = []
    current_lines: list[str] = []
    in_fence = False

    def flush() -> None:
        body = "\n".join(current_lines).strip()
        if body:
            path = [h[1] for h in heading_stack]
            sections.append((path, body))

    for raw_line in markdown.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            current_lines.append(raw_line)
            continue

        if not in_fence:
            m = re.match(r"^(#{1,4})\s+(.+)$", stripped)
            if m:
                flush()
                current_lines = []
                level = len(m.group(1))
                title = m.group(2).strip()
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))
                continue

        current_lines.append(raw_line)

    flush()
    if not sections and markdown.strip():
        sections.append(([page_title], markdown.strip()))
    return sections


def _tokenize_atomic_blocks(section_body: str) -> list[str]:
    """Split a section into paragraphs/tables/lists while keeping fenced code blocks intact."""
    blocks: list[str] = []
    cursor = 0
    for m in FENCE_BLOCK_RE.finditer(section_body):
        before = section_body[cursor : m.start()].strip()
        if before:
            blocks.extend([p.strip() for p in re.split(r"\n{2,}", before) if p.strip()])
        blocks.append(m.group(0).strip())
        cursor = m.end()
    tail = section_body[cursor:].strip()
    if tail:
        blocks.extend([p.strip() for p in re.split(r"\n{2,}", tail) if p.strip()])
    return blocks


def build_semantic_chunks(
    *,
    source_url: str,
    source_type: str,
    page_title: str,
    sections: list[tuple[list[str], str]],
    chunk_max_tokens: int = 450,
    chunk_overlap_tokens: int = 50,
    include_mcp_envelope: bool = True,
) -> list[dict[str, Any]]:
    parsed = urlparse(source_url)
    host = parsed.netloc.lower()
    slug = make_slug(source_url)

    raw_chunks: list[tuple[list[str], str]] = []

    for heading_path, section_body in sections:
        breadcrumb = " > ".join(dict.fromkeys(h for h in heading_path if h))
        header_prefix = f"# {breadcrumb}\n\n" if breadcrumb else ""
        prefix_tokens = estimate_tokens(header_prefix)
        budget = max(80, chunk_max_tokens - prefix_tokens)

        blocks = _tokenize_atomic_blocks(section_body)
        current_blocks: list[str] = []
        current_tokens = 0

        for blk in blocks:
            blk_tokens = estimate_tokens(blk)
            # If a single non-code paragraph exceeds budget, split cleanly by sentences
            if blk_tokens > budget and not blk.startswith("```"):
                sentences = re.split(r"(?<=[.!?])\s+", blk)
                for sent in sentences:
                    s_tok = estimate_tokens(sent)
                    if current_blocks and current_tokens + s_tok > budget:
                        raw_chunks.append((heading_path, header_prefix + "\n\n".join(current_blocks)))
                        overlap_blocks: list[str] = []
                        ov_tok = 0
                        for prev in reversed(current_blocks):
                            pt = estimate_tokens(prev)
                            if ov_tok + pt <= chunk_overlap_tokens:
                                overlap_blocks.insert(0, prev)
                                ov_tok += pt
                            else:
                                break
                        current_blocks = overlap_blocks
                        current_tokens = ov_tok
                    current_blocks.append(sent)
                    current_tokens += s_tok
                continue

            if current_blocks and current_tokens + blk_tokens > budget:
                raw_chunks.append((heading_path, header_prefix + "\n\n".join(current_blocks)))
                overlap_blocks = []
                ov_tok = 0
                for prev in reversed(current_blocks):
                    pt = estimate_tokens(prev)
                    if not prev.startswith("```") and ov_tok + pt <= chunk_overlap_tokens:
                        overlap_blocks.insert(0, prev)
                        ov_tok += pt
                    else:
                        break
                current_blocks = overlap_blocks
                current_tokens = ov_tok

            current_blocks.append(blk)
            current_tokens += blk_tokens

        if current_blocks:
            raw_chunks.append((heading_path, header_prefix + "\n\n".join(current_blocks)))

    total_chunks = len(raw_chunks)
    output_items: list[dict[str, Any]] = []

    for idx, (heading_path, content_md) in enumerate(raw_chunks):
        clean_md = content_md.strip()
        sha256_hex = hashlib.sha256(f"{source_url}::{idx}::{clean_md}".encode("utf-8")).hexdigest()
        chunk_id = f"chk_{sha256_hex[:16]}"
        mcp_uri = f"mcp://docs/{host}/{slug}#chunk-{idx}"
        dedup_path = list(dict.fromkeys(h for h in heading_path if h))
        section_heading = dedup_path[-1] if dedup_path else page_title

        langs = sorted({m.group(1).lower() for m in FENCE_BLOCK_RE.finditer(clean_md) if m.group(1)})
        has_code = "```" in clean_md

        item: dict[str, Any] = {
            "chunkId": chunk_id,
            "mcpUri": mcp_uri,
            "sourceUrl": source_url,
            "sourceType": source_type,
            "pageTitle": page_title,
            "headingPath": dedup_path,
            "sectionHeading": section_heading,
            "chunkIndex": idx,
            "totalPageChunks": total_chunks,
            "estimatedTokens": estimate_tokens(clean_md),
            "charCount": len(clean_md),
            "hasCodeBlock": has_code,
            "codeLanguages": langs,
            "contentSha256": sha256_hex,
            "contentMarkdown": clean_md,
        }

        if include_mcp_envelope:
            item["mcpResource"] = {
                "uri": mcp_uri,
                "name": f"{page_title} - {section_heading} (Chunk {idx + 1}/{total_chunks})",
                "mimeType": "text/markdown",
                "text": clean_md,
                "annotations": {
                    "audience": ["assistant"],
                    "priority": 0.9 if idx == 0 or has_code else 0.75,
                },
            }

        output_items.append(item)

    return output_items


def extract_markdown_links(md_text: str, base_url: str) -> list[str]:
    links: list[str] = []
    for m in MD_LINK_RE.finditer(md_text):
        u = normalize_url(urljoin(base_url, m.group(1)))
        if u and u not in links:
            links.append(u)
    return links
