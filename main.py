import json
import sys
from pathlib import Path

# Allow running directly without installing package
sys.path.insert(0, str(Path(__file__).parent / "src"))

from tripmate.agent.graph import build_agent_graph, run_tripmate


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


def main() -> None:
    graph = build_agent_graph()

    # Single-query mode: python main.py "What should I pack for Tokyo in January?"
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        print_result(run_tripmate(query, graph=graph))
        return

    print("TripMate AI Assistant (type 'exit' to quit)")
    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user_input.lower() in {"exit", "quit", "q"}:
            break
        print_result(run_tripmate(user_input, graph=graph))


if __name__ == "__main__":
    main()