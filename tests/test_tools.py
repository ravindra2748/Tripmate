from unittest.mock import MagicMock, patch
import httpx
import pytest

from tripmate.tools.destination import search_destination_guide
from tripmate.tools.weather import get_weather_forecast
from tripmate.tools.currency import convert_currency

def test_destination_guide_empty_query():
    res = search_destination_guide.invoke({"query": "   "})
    assert len(res) == 1
    assert "ERROR" in res[0]


def test_destination_guide_known_city():
    res = search_destination_guide.invoke({"query": "Tokyo visa and local customs"})
    assert len(res) >= 1
    assert any("Tokyo" in chunk for chunk in res)


def test_weather_missing_params():
    res = get_weather_forecast.invoke({"city": "", "date_or_month": "November"})
    assert "error" in res


def test_weather_invalid_date():
    res = get_weather_forecast.invoke({"city": "Tokyo", "date_or_month": "not-a-date"})
    assert "error" in res


@patch("tripmate.tools.weather.httpx.Client")
def test_weather_success_mocked(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value.__enter__.return_value = mock_client

    geo_resp = MagicMock()
    geo_resp.json.return_value = {
        "results": [{"name": "Reykjavik", "country": "Iceland", "latitude": 64.14, "longitude": -21.94}]
    }
    weather_resp = MagicMock()
    weather_resp.json.return_value = {
        "daily": {
            "temperature_2m_min": [-2.0, -1.0],
            "temperature_2m_max": [3.0, 4.0],
            "precipitation_sum": [2.0, 4.0],
            "weather_code": [71, 3],
        }
    }
    mock_client.get.side_effect = [geo_resp, weather_resp]

    res = get_weather_forecast.invoke({"city": "Reykjavik", "date_or_month": "November"})
    assert res["city"] == "Reykjavik"
    assert res["temp_range_c"] == [-2.0, 4.0]
    assert "snow" in res["conditions"] or "overcast" in res["conditions"]


@patch("tripmate.tools.weather.httpx.Client")
def test_weather_timeout_handling(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value.__enter__.return_value = mock_client
    mock_client.get.side_effect = httpx.TimeoutException("timed out")

    res = get_weather_forecast.invoke({"city": "Tokyo", "date_or_month": "January"})
    assert "error" in res
    assert "timed out" in res["error"].lower()





def test_currency_conversion_mocked(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"date": "2026-12-17", "base": "EUR", "quote": "INR", "rate": 98.76}

    monkeypatch.setattr("tripmate.tools.currency.httpx.get", lambda *args, **kwargs: FakeResponse())

    result = convert_currency.invoke({"amount": 100, "from_currency": "eur", "to_currency": "inr"})
    assert result["from"] == "EUR"
    assert result["to"] == "INR"
    assert result["rate"] == 98.76
    assert result["converted"] == 9876.0