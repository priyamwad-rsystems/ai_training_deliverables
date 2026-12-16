"""Calculator, weather, and a fixed web-search stand-in."""

from __future__ import annotations

import ast
import json
import urllib.parse
import urllib.request

from llm_foundations import ssl_context

_OPS = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.UAdd,
    ast.USub,
)

_PAGES = (
    {
        "title": "Reorder point",
        "text": "A reorder point is the stored on-hand level that starts a buy. It is policy, not a calculated guess.",
    },
    {
        "title": "Pacific Seals gasket quote",
        "text": "Pacific Seals is an approved gasket supplier. Lead time is 6 days and the MOQ is 100.",
    },
    {
        "title": "OTIF",
        "text": "OTIF counts orders that arrived on or before the promise date with every line shipped in full.",
    },
)


class ToolFailure(RuntimeError):
    """A tool could not produce a result after its own checks."""


def calculator(expression: str) -> float:
    """Arithmetic only. Names, calls, and attributes are rejected."""
    tree = ast.parse(expression, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _OPS):
            raise ToolFailure("calculator accepts only numbers and + - * / // % **")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            raise ToolFailure("calculator accepts only numbers")
    value = eval(compile(tree, "<calculator>", "eval"), {"__builtins__": {}}, {})  # noqa: S307
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ToolFailure("calculator did not return a number")
    return float(value)


def weather(city: str) -> dict:
    """Current temperature from the Open-Meteo geocoding and forecast APIs."""
    if not city.strip():
        raise ToolFailure("weather needs a city name")
    query = urllib.parse.urlencode({"name": city, "count": 1})
    geo_url = f"https://geocoding-api.open-meteo.com/v1/search?{query}"
    with urllib.request.urlopen(geo_url, timeout=20, context=ssl_context()) as response:
        geo = json.loads(response.read().decode())
    results = geo.get("results") or []
    if not results:
        raise ToolFailure(f"No weather location matched {city!r}.")
    place = results[0]
    forecast_query = urllib.parse.urlencode(
        {
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "current": "temperature_2m",
        }
    )
    forecast_url = f"https://api.open-meteo.com/v1/forecast?{forecast_query}"
    with urllib.request.urlopen(forecast_url, timeout=20, context=ssl_context()) as response:
        forecast = json.loads(response.read().decode())
    current = forecast.get("current") or {}
    if "temperature_2m" not in current:
        raise ToolFailure("The weather service returned no temperature.")
    return {
        "city": place.get("name"),
        "country": place.get("country"),
        "temperature_c": current["temperature_2m"],
    }


def web_search(query: str) -> list[dict[str, str]]:
    """Keyword overlap against a fixed three-page set. This does not browse the web."""
    words = {word.lower() for word in query.split() if len(word) > 2}
    hits = []
    for page in _PAGES:
        haystack = f"{page['title']} {page['text']}".lower()
        if words and any(word in haystack for word in words):
            hits.append(page)
    if not hits:
        raise ToolFailure(f"Mock search found nothing for {query!r}.")
    return hits
