"""Web search for travel activities and destination research."""

from __future__ import annotations

import logging

from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)


def web_search(query: str) -> dict:
    """Search the web for travel-related information.

    Uses Tavily API for web search. Falls back to a basic response
    if Tavily is not configured.
    """
    settings = get_settings()

    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=settings.tavily_api_key)
        response = client.search(query, max_results=5)

        results = []
        for r in response.get("results", []):
            results.append(
                {
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "snippet": r.get("content", "")[:300],
                }
            )

        logger.info("Web search for '%s' returned %d results", query, len(results))
        return {"query": query, "results": results}

    except ImportError:
        logger.warning("tavily-python not installed")
        return {"query": query, "error": "Tavily not installed"}
    except Exception as e:
        logger.error("Web search failed: %s", e)
        return {"query": query, "error": str(e)}
