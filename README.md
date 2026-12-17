# Docs, Sitemap & OpenAPI to Markdown RAG & MCP Chunker

Convert **developer documentation portals (Docusaurus, Mintlify, GitBook, Nextra, VitePress, MkDocs), `/llms.txt` indexes, `sitemap.xml` feeds, and OpenAPI / Swagger (`openapi.json`) specs** into **heading-aware, code-fence-safe Markdown chunks** at **$0.50 per 1,000 chunks** — using pure async HTTP (`128–256 MB` RAM, **zero headless browser overhead**).

> **Free Tier Calculator**: Apify's **$5.00/mo free Starter credit** covers **10,000 heading-aware Markdown RAG/MCP chunks/month** or **1,660 OpenAPI specs** (the prefilled `docs.apify.com/llms.txt` 1-Click test costs **<$0.01** — no credit card required).

> **Zero-Config 1-Click Test**: Click **Start** with the default `docs.apify.com` input to crawl internal docs links, preserve fenced code blocks intact, and generate SHA-256 vector chunks + `MCP_RESOURCES.json` in seconds.

## Real Output Sample (Dataset Row + Preview Table)

| Vector Chunk ID | MCP Resource URI | Source Type | Page Title | Section Heading | Chunk # | Est. Tokens | Has Code | Languages |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `chk_8f31c9a402e1` | `mcp://docs.apify.com/platform/actors#0` | `html_docs` | Actors — Apify Documentation | Running Actors via API | `0` | `318` | `true` | `bash, python` |
| `chk_4d92b7e110c8` | `mcp://petstore3.swagger.io/api/v3/openapi.json#2` | `openapi_spec` | Swagger Petstore 3.0 | `POST /pet` — Add a new pet | `2` | `264` | `true` | `json` |

```json
{
  "chunkId": "chk_8f31c9a402e1b7d5",
  "sha256Hash": "8f31c9a402e1b7d5c6094a21f8e30d19b4c271a8e0f5d3129a7c6b4e102f9d83",
  "mcpUri": "mcp://docs.apify.com/platform/actors#0",
  "sourceUrl": "https://docs.apify.com/platform/actors",
  "sourceType": "html_docs",
  "pageTitle": "Actors — Apify Documentation",
  "sectionHeading": "Actors > Running Actors via API",
  "chunkIndex": 0,
  "estimatedTokens": 318,
  "hasCodeBlock": true,
  "codeLanguages": ["bash", "python"],
  "contentMarkdown": "## Running Actors via API\n\nTrigger any Actor run asynchronously or synchronously via REST API v2:\n\n```bash\ncurl -X POST https://api.apify.com/v2/acts/apify~hello-world/runs?token=<APIFY_TOKEN>\n```",
  "mcpEnvelope": {
    "uri": "mcp://docs.apify.com/platform/actors#0",
    "name": "Actors — Running Actors via API (Chunk 0)",
    "mimeType": "text/markdown"
  }
}
```

## Key Capabilities

1. **Multi-Format Developer Ingestion (`HTML Docs` + `llms.txt` + `sitemap.xml` + `OpenAPI 3.x / Swagger 2.0`)**
   - Automatically detects HTML documentation, raw Markdown / `llms.txt`, XML sitemaps, and OpenAPI JSON specifications.
   - Strips navigation chrome, sidebars, cookie banners, TOCs, and scripts while converting headings, fenced code blocks (with detected language tags), lists, and HTML tables into clean GitHub-Flavored Markdown (GFM).
   - Converts OpenAPI endpoints (`path` + HTTP method, parameters, request body schema, response codes) into self-contained endpoint reference chunks.

2. **Heading-Aware & Code-Fence-Safe Semantic Chunking**
   - Splits content along semantic `H1 -> H2 -> H3 -> H4` boundaries first and respects your `chunkMaxTokens` and `chunkOverlapTokens` budget without slicing fenced code blocks mid-snippet.
   - Attaches hierarchical `headingPath` breadcrumbs onto every chunk so vector retrieval never loses parent context.

3. **Deterministic Vector DB IDs & Model Context Protocol (MCP) Envelopes**
   - Generates deterministic SHA-256 `chunkId` and `contentSha256` hashes for zero-duplicate incremental re-indexing.
   - Outputs an MCP `resources/read`-compatible object (`mcpResource` with `uri` like `mcp://docs/docs.apify.com/platform-actors#chunk-1`, `mimeType: "text/markdown"`, `text`, and `annotations`).
   - Writes a merged `LLMS_CONTEXT_BUNDLE.md` and `RUN_SUMMARY.json` to the run's Key-Value Store for instant single-file pasting into Claude, Cursor, Windsurf, or Gemini.

## Example Output Item

```json
{
  "chunkId": "chk_7f83b1657ff1fc53",
  "mcpUri": "mcp://docs/docs.apify.com/platform-actors#chunk-0",
  "sourceUrl": "https://docs.apify.com/platform/actors",
  "sourceType": "html_docs",
  "pageTitle": "Actors | Apify Documentation",
  "headingPath": ["Actors", "What is an Actor?"],
  "sectionHeading": "What is an Actor?",
  "chunkIndex": 0,
  "totalPageChunks": 4,
  "estimatedTokens": 284,
  "charCount": 1136,
  "hasCodeBlock": true,
  "codeLanguages": ["javascript", "python"],
  "contentSha256": "7f83b1657ff1fc53b92dc18148a1d65dfc2d4b1fa3d677284addd200126d9069",
  "contentMarkdown": "# Actors > What is an Actor?\n\nActors are serverless cloud programs...",
  "mcpResource": {
    "uri": "mcp://docs/docs.apify.com/platform-actors#chunk-0",
    "name": "Actors - What is an Actor? (Chunk 1/4)",
    "mimeType": "text/markdown",
    "text": "# Actors > What is an Actor?\n\nActors are serverless cloud programs...",
    "annotations": {
      "audience": ["assistant"],
      "priority": 0.9
    }
  }
}
```

## Quick Integrations

- **Apify MCP Server (`@apify/actors-mcp-server`)**: Expose this Actor directly as an on-demand documentation & OpenAPI ingestion tool for Claude Desktop, Cursor, or custom AI agents.
- **Vector Databases**: Upsert `chunkId` as primary ID, `contentMarkdown` for embedding, and `headingPath` / `sourceUrl` / `codeLanguages` as filterable metadata.

## Transparent Pay-Per-Event (PPE) Pricing

| Event | Unit Price | Per 1,000 Units | When Charged |
| --- | --- | --- | --- |
| `semantic-rag-chunk` | `$0.0005` | `$0.50` | Per heading-aware, code-fence-safe Markdown chunk with SHA-256 ID & MCP envelope |
| `openapi-spec-parsed` | `$0.003` | `$3.00` | Per OpenAPI 3.x / Swagger 2.0 specification converted into structured tool docs |
| `context-bundle-compiled` | `$0.002` | `$2.00` | Once per run when `LLMS_CONTEXT_BUNDLE.md` is compiled |

Every run writes `BILLING_TELEMETRY.json` to Key-Value Store and honors your Apify `Maximum cost per run` budget limit.

## Quick Start: API & MCP Agent Integration

### 1. Call via Python (`apify-client`)
```python
from apify_client import ApifyClient

client = ApifyClient("YOUR_APIFY_API_TOKEN")
run = client.actor("ponderable_zeitgeist/mcp-docs-openapi-rag-chunker").call(run_input={
  "startUrls": [
    {
      "url": "https://docs.apify.com/llms.txt"
    }
  ],
  "maxPages": 10,
  "chunkMaxTokens": 500
})

for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item)
```

### 2. Connect directly to Claude Desktop, Cursor, or Windsurf via Apify MCP
Every input field is strictly typed for zero-hallucination AI Agent tool calling via `https://mcp.apify.com`:
```json
{
  "mcpServers": {
    "apify-mcp-docs-openapi-rag-chunker": {
      "url": "https://mcp.apify.com/sse?actors=ponderable_zeitgeist/mcp-docs-openapi-rag-chunker",
      "headers": {
        "Authorization": "Bearer YOUR_APIFY_API_TOKEN"
      }
    }
  }
}
```

Or add in 1 command via **Claude Code CLI**:
```bash
claude mcp add --transport sse apify-mcp-docs-openapi-rag-chunker "https://mcp.apify.com/sse?actors=ponderable_zeitgeist/mcp-docs-openapi-rag-chunker" --header "Authorization: Bearer YOUR_APIFY_API_TOKEN"
```

### 3. Scheduled Automation & Custom Enterprise Pipelines
- **n8n / Make / Zapier Webhooks**: Pair with Apify Schedules to push structured JSON alerts directly into Slack, HubSpot, Salesforce, Clay, or Airtable.
- **Search Tags**: Documentation to Markdown RAG chunker, OpenAPI & Swagger to AI agent tools converter, llms.txt & sitemap vector DB ingestion, LangChain LlamaIndex MCP server chunker.

