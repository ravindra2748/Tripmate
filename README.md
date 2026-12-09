# TripMate – Agentic Travel Assistant

TripMate is a modular, tool-using AI agent built with **LangGraph**, **Groq (`openai/gpt-oss-120b`)**, **FAISS + `all-MiniLM-L6-v2`** (RAG), and the **Open-Meteo API**. It dynamically routes natural-language travel queries to the appropriate tool(s), chains multiple tools for multi-faceted questions (such as packing advice), recovers from tool errors, and cleanly refuses out-of-scope requests.

---

## Architecture

```mermaid
flowchart LR
    U[User Query] --> V[Input Validation]
    V --> A[LangGraph Agent Core<br/>Groq openai/gpt-oss-120b]
    A -->|Tool Call| T1[search_destination_guide<br/>FAISS + MiniLM RAG]
    A -->|Tool Call| T2[get_weather_forecast<br/>Open-Meteo Forecast & Archive]
    T1 --> D[(4-City Destination<br/>Data Pack)]
    T2 --> O[(Open-Meteo API)]
    T1 -->|Relevant Chunks| A
    T2 -->|Weather JSON| A
    A -->|Structured Trace + Final Answer| U