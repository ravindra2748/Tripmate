import os
import pytest
from tripmate.agent.graph import build_agent_graph, run_tripmate

pytestmark = pytest.mark.skipif(
    not os.getenv("GROQ_API_KEY"),
    reason="GROQ_API_KEY not set",
)


@pytest.fixture(scope="module")
def agent_graph():
    return build_agent_graph()


def test_single_tool_rag_routing(agent_graph):
    res = run_tripmate("What are the local customs and tipping rules in Tokyo?", graph=agent_graph)
    assert "search_destination_guide" in res["tools_called"]
    assert "get_weather_forecast" not in res["tools_called"]


def test_single_tool_weather_routing(agent_graph):
    res = run_tripmate("What is the weather like in Barcelona in July?", graph=agent_graph)
    assert "get_weather_forecast" in res["tools_called"]


def test_multi_tool_packing_routing(agent_graph):
    res = run_tripmate("What should I pack for Reykjavik in November?", graph=agent_graph)
    assert "search_destination_guide" in res["tools_called"]
    assert "get_weather_forecast" in res["tools_called"]


def test_out_of_scope_no_tool(agent_graph):
    res = run_tripmate("Can you book a flight from Delhi to Bangkok for next Friday?", graph=agent_graph)
    assert res["tools_called"] == []
    assert any(word in res["answer"].lower() for word in ["cannot", "can't", "unable", "book"])