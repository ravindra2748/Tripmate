import asyncio
import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from tripmate.agent.prompts import SYSTEM_PROMPT
from tripmate.config import settings
from tripmate.logger import get_logger, log_event
from tripmate.tools.currency import convert_currency
from tripmate.tools.destination import search_destination_guide
from tripmate.tools.weather import get_weather_forecast

logger = get_logger("tripmate.agent", settings.log_level)

LOCAL_TOOLS = [search_destination_guide, get_weather_forecast, convert_currency]


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def build_agent_graph(llm: Any | None = None, extra_tools: list[Any] | None = None):
    """Build and compile the TripMate LangGraph workflow (local + optional MCP tools)."""
    tools = [*LOCAL_TOOLS, *(extra_tools or [])]
    model = llm or ChatGroq(
        model=settings.groq_model,
        api_key=settings.groq_api_key,
        temperature=0,
        max_retries=6,
    )
    model_with_tools = model.bind_tools(tools)

    async def agent_node(state: AgentState) -> dict[str, list[BaseMessage]]:
        messages = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        response = await model_with_tools.ainvoke(messages)

        tool_calls = getattr(response, "tool_calls", []) or []
        log_event(
            logger,
            "agent_decision",
            decision="call_tools" if tool_calls else "final_response",
            selected_tools=[tc["name"] for tc in tool_calls],
            tool_args=[tc["args"] for tc in tool_calls],
        )
        return {"messages": [response]}

    def should_continue(state: AgentState) -> str:
        last_message = state["messages"][-1]
        if isinstance(last_message, AIMessage) and last_message.tool_calls:
            return "tools"
        return END

    tool_node = ToolNode(tools)

    workflow = StateGraph(AgentState)
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", tool_node)

    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    workflow.add_edge("tools", "agent")

    return workflow.compile()


def extract_trace(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    trace: list[dict[str, Any]] = []
    for msg in messages:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for tc in msg.tool_calls:
                trace.append({"step": "tool_call", "tool": tc["name"], "args": tc["args"]})
        elif isinstance(msg, ToolMessage):
            preview = str(msg.content)
            trace.append(
                {
                    "step": "tool_result",
                    "tool": msg.name,
                    "output_preview": preview[:300] + ("..." if len(preview) > 300 else ""),
                }
            )
    return trace


async def run_tripmate_async(query: str, graph: Any | None = None) -> dict[str, Any]:
    """Async entrypoint required when MCP tools are bound to the graph."""
    cleaned = (query or "").strip()
    if not cleaned:
        log_event(logger, "input_validation_error", level="WARNING", error="Empty user query")
        return {
            "query": query,
            "answer": "Please enter a travel question.",
            "tools_called": [],
            "trace": [],
            "latency_ms": 0.0,
        }

    start = time.perf_counter()
    compiled = graph or build_agent_graph()

    try:
        result_state = await compiled.ainvoke(
            {"messages": [HumanMessage(content=cleaned)]},
            config={"recursion_limit": 15},
        )
        messages = result_state["messages"]
        final_answer = messages[-1].content
        trace = extract_trace(messages)
        tools_called = [step["tool"] for step in trace if step["step"] == "tool_call"]
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        log_event(
            logger,
            "agent_run_complete",
            query=cleaned,
            tools_called=tools_called,
            latency_ms=latency_ms,
        )
        return {
            "query": cleaned,
            "answer": final_answer,
            "tools_called": tools_called,
            "trace": trace,
            "latency_ms": latency_ms,
        }
    except Exception as exc:
        log_event(logger, "agent_run_error", level="ERROR", query=cleaned, error=str(exc))
        return {
            "query": cleaned,
            "answer": f"I ran into an internal error while processing your request: {exc}",
            "tools_called": [],
            "trace": [],
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        }


def run_tripmate(query: str, graph: Any | None = None) -> dict[str, Any]:
    """Sync wrapper so existing CLI scripts and pytest tests continue to work."""
    return asyncio.run(run_tripmate_async(query, graph=graph))