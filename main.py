import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from tripmate.agent.graph import build_agent_graph, run_tripmate_async
from tripmate.tools.destination import get_vector_store
from tripmate.tools.mcp_flights import load_flight_mcp_tools


def print_result(result: dict) -> None:
    print("\n" + "=" * 70)
    print(f"QUERY: {result['query']}")
    print("-" * 70)
    print("REASONING / TOOL TRACE:")
    if not result["trace"]:
        print("  (No tools called)")
    else:
        for i, step in enumerate(result["trace"], 1):
            print(f"  {i}. {json.dumps(step, ensure_ascii=False)}")
    print("-" * 70)
    print(f"FINAL ANSWER ({result['latency_ms']} ms):\n{result['answer']}")
    print("=" * 70 + "\n")


async def async_main() -> None:
    get_vector_store()
    mcp_tools = await load_flight_mcp_tools()
    graph = build_agent_graph(extra_tools=mcp_tools)

    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        print_result(await run_tripmate_async(query, graph=graph))
        return

    print(f"TripMate AI Assistant ready ({len(mcp_tools)} MCP flight tools loaded). Type 'exit' to quit.")
    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user_input.lower() in {"exit", "quit", "q"}:
            break
        print_result(await run_tripmate_async(user_input, graph=graph))


if __name__ == "__main__":
    asyncio.run(async_main())