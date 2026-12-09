import os
import pytest
from tripmate.agent.graph import build_agent_graph, run_tripmate

pytestmark = pytest.mark.skipif(
    not os.getenv("GROQ_API_KEY"),
    reason="GROQ_API_KEY not set",
)


def test_end_to_end_multi_tool_packing_flow():
    graph = build_agent_graph()
    result = run_tripmate("I'm visiting Bangkok in August. What should I pack and keep in mind?", graph=graph)

    assert "search_destination_guide" in result["tools_called"]
    assert "get_weather_forecast" in result["tools_called"]
    assert len(result["trace"]) >= 4  # 2 calls + 2 results
    assert len(result["answer"]) > 100