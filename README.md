# MCP & RAG Documentation, Sitemap & OpenAPI Chunker

Turn developer documentation portals (Docusaurus, Mintlify, GitBook, Nextra, VitePress, MkDocs, ReadTheDocs), `/llms.txt` indexes, `sitemap.xml` feeds, and OpenAPI / Swagger specifications (`openapi.json`) into **heading-aware, code-fence-safe Markdown chunks** ready for **Model Context Protocol (MCP) servers**, **LangChain**, **LlamaIndex**, and vector databases (**Pinecone, Qdrant, Weaviate, Milvus, pgvector**).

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
  "chunkTargetTokens": 500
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

### 3. Scheduled Automation & Custom Enterprise Pipelines
- **n8n / Make / Zapier Webhooks**: Pair with Apify Schedules to push structured JSON alerts directly into Slack, HubSpot, Salesforce, Clay, or Airtable.
- **Search Tags**: Documentation to Markdown RAG chunker, OpenAPI & Swagger to AI agent tools converter, llms.txt & sitemap vector DB ingestion, LangChain LlamaIndex MCP server chunker.

