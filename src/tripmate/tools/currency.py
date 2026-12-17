import time
import httpx
from langchain_core.tools import tool

from tripmate.config import settings
from tripmate.logger import get_logger, log_event

logger = get_logger("tripmate.tools.currency", settings.log_level)


@tool
def convert_currency(amount: float, from_currency: str, to_currency: str) -> dict:
    """Convert an amount from one 3-letter ISO currency code to another using live reference rates (e.g., EUR to INR)."""
    start = time.perf_counter()
    base = from_currency.strip().upper()
    quote = to_currency.strip().upper()

    if base == quote:
        return {"amount": amount, "from": base, "to": quote, "rate": 1.0, "converted": round(amount, 2)}

    try:
        resp = httpx.get(
            f"https://api.frankfurter.dev/v2/rate/{base.lower()}/{quote.lower()}",
            timeout=settings.weather_api_timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        rate = float(data["rate"])
        result = {
            "amount": amount,
            "from": base,
            "to": quote,
            "rate": rate,
            "converted": round(amount * rate, 2),
            "date": data.get("date"),
        }
        log_event(
            logger,
            "tool_call_complete",
            tool="convert_currency",
            args={"amount": amount, "from": base, "to": quote},
            result=result,
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
        )
        return result
    except Exception as exc:
        log_event(logger, "tool_error", level="ERROR", tool="convert_currency", error=str(exc))
        return {"error": f"Failed to convert {base} to {quote}: {exc}"}