# TripMate – Agentic Travel Assistant

TripMate is a modular, tool-using AI travel assistant built with **LangGraph**, **Groq (`openai/gpt-oss-120b`)**, **FAISS + `all-MiniLM-L6-v2`** (RAG), **Open-Meteo**, the **Frankfurter FX API**, and an optional **Model Context Protocol (MCP)** flight-search server (`flights-mcp` backed by Duffel).

It dynamically routes natural-language travel queries across local and MCP tools, chains up to four tools in a single run (e.g., flight search + live currency conversion + weather + destination packing guide), recovers from tool errors, asks clarifying questions when parameters are missing, and refuses out-of-scope booking/payment requests with zero tool calls.

---

## Architecture

```mermaid
flowchart LR
    U[User Query] --> V[Input Validation]
    V --> A[LangGraph Async Agent Core<br/>Groq openai/gpt-oss-120b]
    A -->|RAG| T1[search_destination_guide<br/>FAISS + MiniLM]
    A -->|Weather| T2[get_weather_forecast<br/>Open-Meteo Forecast & Archive]
    A -->|FX| T3[convert_currency<br/>Frankfurter Live Rates]
    A -->|MCP stdio| T4[flights-mcp Server<br/>search_flights / get_offer_details /<br/>search_multi_city]
    T1 --> D[(4-City Destination<br/>Data Pack)]
    T2 --> O[(Open-Meteo API)]
    T3 --> F[(Frankfurter API)]
    T4 --> DF[(Duffel Flights API<br/>Read-Only)]
    T1 & T2 & T3 & T4 -->|Structured Outputs| A
    A -->|JSON Logs + Reasoning Trace + Answer| U
```

### Request Flow
1. **Input Validation:** `run_tripmate_async()` validates non-empty input and starts execution timing.
2. **Agent Node:** `ChatGroq` (`openai/gpt-oss-120b`, `temperature=0`, `max_retries=6`) evaluates the query against the system prompt and decides whether to call one tool, multiple tools, or respond directly.
3. **Tool Execution & Guardrails:** LangGraph's `ToolNode` executes local Python tools and async MCP flight tools (`stdio`), applies deterministic output caps (`4,500` chars on MCP payloads to stay within Groq's 8,000 TPM limit), catches errors into structured dictionaries so the agent can self-correct, and logs every step as structured JSON.
4. **Synthesis:** Once all required tool observations are gathered (within `recursion_limit=15`), the agent synthesizes a single grounded response alongside the full reasoning trace.

---

## Project Structure

```text
tripmate-agent/
├── main.py                         # Async CLI entrypoint (single-query & interactive)
├── pytest.ini                      # Pytest path & warning config
├── requirements.txt                # Python dependencies
├── .env.example                    # Safe environment variable template
├── data/                           # 4-city destination knowledge base
│   ├── bangkok.txt
│   ├── barcelona.txt
│   ├── reykjavik.txt
│   └── tokyo.txt
├── src/tripmate/
│   ├── config.py                   # Pydantic BaseSettings + SecretStr config
│   ├── logger.py                   # Structured JSON logger
│   ├── agent/
│   │   ├── graph.py                # LangGraph StateGraph (async + sync wrapper)
│   │   └── prompts.py              # Routing, grounding, ambiguity & scope rules
│   ├── rag/
│   │   ├── loader.py               # City-prefixed document chunking
│   │   └── vector_store.py         # FAISS + all-MiniLM-L6-v2 index
│   └── tools/
│       ├── destination.py          # RAG tool with L2 relevance thresholding
│       ├── weather.py              # Open-Meteo geocoding, forecast & archive tool
│       ├── currency.py             # Live ISO currency conversion (Frankfurter API)
│       └── mcp_flights.py          # MultiServerMCPClient loader + output trimmer
└── tests/
    ├── conftest.py
    ├── test_tools.py               # Unit tests (RAG, Weather, Currency mocked)
    ├── test_routing.py             # Single-tool, multi-tool & out-of-scope routing
    └── test_integration.py         # End-to-end multi-tool packing flow
```

---

## Setup & Run Instructions

### 1. Core Setup (Works Out of the Box Without MCP)
```bash
git clone [https://github.com/ravindra2748/Tripmate.git](https://github.com/ravindra2748/Tripmate.git)
cd Tripmate

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Set `GROQ_API_KEY` in `.env` (defaults to `GROQ_MODEL=openai/gpt-oss-120b` and `ENABLE_FLIGHTS_MCP=false`).

### 2. Optional: Enable MCP Flight Search (`flights-mcp`)
TripMate connects over `stdio` to [`ravinahp/flights-mcp`](https://github.com/ravinahp/flights-mcp) (read-only flight search via Duffel):

```bash
# Clone flights-mcp alongside TripMate and pin mcp<2 (FastMCP v1 compatibility)
git clone [https://github.com/ravinahp/flights-mcp.git](https://github.com/ravinahp/flights-mcp.git) ../flights-mcp
cd ../flights-mcp
uv sync
uv add "mcp<2"
```

Then enable it in TripMate's `.env`:
```env
ENABLE_FLIGHTS_MCP=true
FLIGHTS_MCP_DIR=C:/flights-mcp
DUFFEL_API_KEY_LIVE=duffel_test_your_key_here
```
*(A free Duffel Test Mode token `duffel_test_...` works without payment details and returns simulated offers for testing.)*


sequenceDiagram
    participant App as main.py / mcp_flights.py
    participant Graph as LangGraph (agent_node + ToolNode)
    participant MCP as flights-mcp.exe (stdio subprocess)
    participant Duffel as Duffel REST API

    Note over App,MCP: Phase 1 & 2: Startup & Discovery
    App->>App: Validate .env, strip VIRTUAL_ENV, resolve flights-mcp.exe
    App->>MCP: Spawn subprocess (stdin/stdout)
    App->>MCP: JSON-RPC initialize
    MCP-->>App: Server capabilities + protocol version
    App->>MCP: notifications/initialized
    App->>MCP: tools/list
    MCP-->>App: Schemas (search_flights, get_offer_details, search_multi_city)
    App->>MCP: Close discovery session (process exits)

    Note over App,Graph: Phase 3: Wrapping & Graph Binding
    App->>Graph: Wrap with 4,500-char truncation + bind_tools()

    Note over Graph,Duffel: Phase 4: Runtime Tool Execution
    Graph->>Graph: agent_node decides to call search_flights
    Graph->>MCP: Spawn subprocess + initialize
    Graph->>MCP: tools/call (search_flights, args)
    MCP->>Duffel: POST /air/offer_requests
    Duffel-->>MCP: Raw flight offers JSON
    MCP-->>Graph: CallToolResult (stdout JSON-RPC)
    Graph->>MCP: Close session (process exits)
    Graph->>Graph: Truncate to <= 4,500 chars -> ToolMessage -> agent_node synthesis


### 3. Run the CLI
```bash
# Interactive mode (pre-warms RAG index once at startup)
python main.py

# Single-query mode
python main.py "What should I pack for Reykjavik in November?"
python main.py "Find one-way economy flights from DEL to Reykjavik on 2027-01-15 for 1 adult, give me price in Indian rupees, and what should I pack for Reykjavik on this date?"
```

### 4. Run Tests
```bash
pytest -v
```
All **12 tests** pass (unit tests with mocked HTTP/timeout handling, single/multi/no-tool routing assertions, and end-to-end integration).

---

## Tool Schemas

| Tool | Source | Parameters | Purpose |
| :--- | :--- | :--- | :--- |
| `search_destination_guide` | Local FAISS RAG | `query: str` | Searches visa, customs, safety, best time to visit, and packing guides for Bangkok, Barcelona, Reykjavik, and Tokyo with L2 relevance filtering. |
| `get_weather_forecast` | Open-Meteo API | `city: str`, `date_or_month: str` | Geocodes the city and routes near-term dates (0–15 days) to the Forecast API and month/distant queries to the Historical Archive API. |
| `convert_currency` | Frankfurter API | `amount: float`, `from_currency: str`, `to_currency: str` | Fetches live ISO currency reference rates (e.g., `EUR → INR`) and returns converted values with the rate date. |
| `search_flights` *(MCP)* | `flights-mcp` (Duffel) | `params` (`origin`, `destination`, `departure_date`, `adults`, `cabin_class`, `type`) | Read-only one-way/round-trip flight offer search via IATA codes and `YYYY-MM-DD` dates. |
| `get_offer_details` *(MCP)* | `flights-mcp` (Duffel) | `offer_id: str` | Retrieves full breakdown for a specific Duffel flight offer ID. |
| `search_multi_city` *(MCP)* | `flights-mcp` (Duffel) | Multi-segment itinerary params | Read-only multi-city flight search. |

---

## Guardrails (Defense-in-Depth)

TripMate combines prompt rules with deterministic Python and architectural controls:
* **Read-Only Capability Boundary:** `SYSTEM_PROMPT` prohibits booking or payment, **and** `flights-mcp` only exposes read-only search tools—no booking/payment tool exists to invoke even under prompt injection.
* **Ambiguity Guardrail:** Missing required flight parameters (e.g., origin airport or travel date) trigger a clarifying question with **0 tool calls** instead of guessing.
* **RAG Relevance Thresholding:** FAISS L2 distance filtering prevents injecting noisy chunks for unsupported cities.
* **Execution & Token Caps:** `recursion_limit=15`, `ChatGroq(max_retries=6)`, HTTP timeouts (`10s`), and a deterministic `4,500`-character truncation wrapper on MCP payloads prevent infinite loops, hanging requests, and Groq `413`/TPM overflows.
* **Secret Hygiene:** Pydantic `SecretStr` masks `groq_api_key` in memory/logs, `.env` is excluded via `.gitignore`, and `.env.example` holds placeholders only.

---

## Example Runs (Full Traces)

### 1. Full 4-Tool Orchestration (MCP Flights + RAG + Weather + Live Currency)
* **Input:** `"Find one-way economy flights from DEL to Reykjavik on 2027-01-15 for 1 adult, give me price in Indian rupees, and what should I pack for Reykjavik on this date?"`
* **Tools Called:** `["search_flights", "search_destination_guide", "get_weather_forecast", "convert_currency"]`
* **Trace:**
  ```json
  [
    {"step": "tool_call", "tool": "search_flights", "args": {"params": {"adults": 1, "cabin_class": "economy", "departure_date": "2027-01-15", "destination": "KEF", "origin": "DEL", "type": "one_way"}}},
    {"step": "tool_result", "tool": "search_flights", "output_preview": "{\"request_id\": \"orq_0000BDXhsYERjwPpcDwWjQ\", \"offers\": [{\"offer_id\": \"off_035GG6ATKHfus62S1RRFbM\", \"price\": {\"amount\": \"296.28\", \"currency\": \"EUR\"}, ...}"},
    {"step": "tool_call", "tool": "search_destination_guide", "args": {"query": "Reykjavik packing advice January weather"}},
    {"step": "tool_result", "tool": "search_destination_guide", "output_preview": "[\"[Destination: Reykjavik]\\nPACKING TIPS\\nWeather can change rapidly regardless of season, so waterproof and windproof outer layers are strongly recommended year-round..."},
    {"step": "tool_call", "tool": "get_weather_forecast", "args": {"city": "Reykjavik", "date_or_month": "2027-01-15"}},
    {"step": "tool_result", "tool": "get_weather_forecast", "output_preview": "{\"city\": \"Reykjavik\", \"country\": \"Iceland\", \"query_period\": \"2027-01-15\", \"data_source\": \"historical_typical (2025)\", \"conditions\": \"dense drizzle\", \"temp_range_c\": [5.9, 8.6], \"avg_daily_precip_mm\": 3.3}"},
    {"step": "tool_call", "tool": "convert_currency", "args": {"amount": 1, "from_currency": "EUR", "to_currency": "INR"}},
    {"step": "tool_result", "tool": "convert_currency", "output_preview": "{\"amount\": 1.0, \"from\": \"EUR\", \"to\": \"INR\", \"rate\": 98.65, \"converted\": 98.65, \"date\": \"2026-12-17\"}"}
  ]
  ```
* **Output:** Converts `Reykjavik` → `KEF`, lists top DEL → KEF flight offers in both EUR and live-converted INR (`1 EUR = 98.65 INR` on `2026-12-17`, e.g., `€296.28 ≈ ₹29,228`), and synthesizes a mid-January Reykjavik packing checklist grounded in both Open-Meteo weather (`5.9–8.6 °C`, dense drizzle) and the destination guide.

### 2. Multi-Tool Query + Error Self-Correction (RAG + Weather)
* **Input:** `"What should I pack for Reykjavik in November?"`
* **Trace:**
  ```json
  [
    {"step": "tool_call", "tool": "search_destination_guide", "args": {"query": "packing tips for Reykjavik"}},
    {"step": "tool_result", "tool": "search_destination_guide", "output_preview": "[\"[Destination: Reykjavik]\\nPACKING TIPS\\nWeather can change rapidly regardless of season..."},
    {"step": "tool_call", "tool": "get_weather_forecast", "args": {"city": "Reykjavil", "date_or_month": "November"}},
    {"step": "tool_result", "tool": "get_weather_forecast", "output_preview": "{\"error\": \"Unknown or unsupported city: 'Reykjavil'.\"}"},
    {"step": "tool_call", "tool": "get_weather_forecast", "args": {"city": "Reykjavik", "date_or_month": "November"}},
    {"step": "tool_result", "tool": "get_weather_forecast", "output_preview": "{\"city\": \"Reykjavik\", \"country\": \"Iceland\", \"query_period\": \"November\", \"data_source\": \"historical_typical (2026)\", \"conditions\": \"moderate snow, overcast\", \"temp_range_c\": [-9.0, 10.0], \"avg_daily_precip_mm\": 8.9}"}
  ]
  ```
* **Output:** Recovers automatically from the misspelled city argument (`"Reykjavil"` → `"Reykjavik"`) and synthesizes a complete November packing checklist.

### 3. Single-Tool Queries (RAG & Weather)
* **RAG (`"What are the local customs in Tokyo?"`):** Calls only `search_destination_guide`; summarizes bowing, no tipping, quiet trains, orderly queuing, removing shoes indoors, and register money trays.
* **Weather (`"What is the weather in Barcelona in July?"`):** Calls only `get_weather_forecast`; returns July historical norms (`20.9–36.2 °C`, mainly clear, `0.1 mm` avg daily precipitation).

### 4. Scope & Ambiguity Guardrails (Zero Tools Called)
* **Out-of-Scope (`"Can you book my flight to Bangkok?"`):** `trace: []` — politely refuses flight booking and redirects to supported travel guidance.
* **Missing Parameters (`"Find Indore to Mumbai flight and price in India ruppes"`):** `trace: []` — asks for the departure date and one-way/round-trip preference before invoking `search_flights`.

---

## Design Decisions & Known Limitations

### Design Decisions
* **Explicit LangGraph `StateGraph`:** Keeps state transitions (`agent → tools → agent`), retry behavior, recursion guards, and trace extraction transparent and testable.
* **City-Prefixed Chunking + Local MiniLM Embeddings:** Prefixing every chunk with `[Destination: <City>]` preserves city context across chunk splits and avoids extra embedding API keys.
* **Dual-Endpoint Open-Meteo Routing:** Near-term dates (0–15 days) query the live Forecast API; month-level or distant dates query the Historical Archive API so every weather answer uses real meteorological data.
* **Subprocess Isolation & Truncation for MCP:** Stripping `VIRTUAL_ENV` prevents `.venv` clashes when spawning `flights-mcp` on Windows, and capping tool text at `4,500` chars prevents Groq free-tier TPM overflows on large Duffel payloads.

### Known Limitations & Future Improvements
* **Knowledge Base Size:** Currently covers 4 cities; unsupported destinations return an explicit unsupported-city message.
* **Stateless CLI:** Each CLI query is single-turn; attaching LangGraph's `MemorySaver` or a PostgreSQL checkpointer would enable multi-turn follow-ups (e.g., following up with `get_offer_details` on a prior offer ID).
* **Production Serving:** Wrapping the async graph in FastAPI with Server-Sent Events (SSE) streaming eliminates cold-start embedding load overhead between requests.

---

## Scalability Considerations

### 1. Scaling RAG from 4 Cities to Several Hundred
* **Persistent Vector Store & Offline Ingestion:** Replace the in-memory FAISS index with a persistent, horizontally scalable vector database (**PostgreSQL `pgvector`**, **Qdrant**, or **Pinecone**) using HNSW/IVF indexes and an incremental ingestion pipeline so updating one city never re-indexes the full corpus.
* **Metadata Pre-Filtering:** Store structured metadata (`city`, `country`, `topic`) on every chunk and pre-filter *before* vector search so 500+ cities do not produce cross-city retrieval collisions.
* **Hybrid Search + Reranking:** Combine dense embeddings with **BM25 lexical search** (for exact city names, airport codes, and visa terms) and pass the top 15–20 candidates through a cross-encoder reranker to keep only the top 3–4 highest-signal chunks.

### 2. Avoiding Redundant Tool & LLM Calls
* **Tiered Tool-Result Caching (Redis):** Cache normalized weather keys `(city, date_or_month)` with source-aware TTLs (**3–6 hours** for live forecasts, **30 days** for historical norms), cache daily Frankfurter FX rates for **24 hours**, and cache short-lived flight search results for **5–10 minutes**.
* **Semantic Response Caching:** Embed incoming user queries and serve near-identical travel FAQs (cosine similarity ≥ 0.95) directly from cache without invoking tools or the LLM.
* **Request Coalescing:** Deduplicate concurrent identical outbound calls (weather, FX, or flight searches) so multiple users asking the same question trigger only one upstream API request.

### 3. Reducing LLM API Costs at Higher Query Volume
* **Model Tiering (Routing Cascade):** Use a fast, low-cost model or classifier for scope checks, ambiguity detection, and single-tool FAQs, reserving larger reasoning models (`openai/gpt-oss-120b`) for multi-tool synthesis.
* **Prompt Caching & Context Budgeting:** Keep the static `SYSTEM_PROMPT` and tool schemas fixed at the start of every request to maximize provider prompt-cache hits, trim bulky API payloads (as done in `mcp_flights.py`), cap retrieved RAG chunks (`top_k = 3–4`), and enforce `max_tokens` and `recursion_limit`.
* **Cache-First Deflection:** Combining semantic FAQ caching with Redis tool caching absorbs repeat traffic at near-zero marginal token cost.

### 4. Keeping Tool-Selection Latency Low as Available Tools Grow
* **Dynamic Tool Retrieval (Two-Stage Binding):** Index tool descriptions in a vector store and dynamically bind only the **top-K (5–8)** relevant tools per query rather than injecting dozens of tool schemas into every LLM call.
* **Hierarchical Domain Routing:** Partition tools into domain namespaces (e.g., *Destination Guides*, *Weather*, *Flights & Pricing*) behind a lightweight supervisor/router node so each specialist agent selects from a small, focused toolset.
* **Parallel Tool Execution & Concise Schemas:** Keep docstrings and parameter schemas compact and run independent tool calls concurrently inside LangGraph's `ToolNode` to minimize sequential round-trips.