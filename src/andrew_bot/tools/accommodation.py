"""Airbnb accommodation search via MCP server."""

from __future__ import annotations

import json
import logging
import os
import shutil

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

logger = logging.getLogger(__name__)


def _build_server_params() -> StdioServerParameters:
    """Build MCP server params with a PATH that includes Node.js install dirs.

    `npx` is a JS file with a `#!/usr/bin/env node` shebang. If the subprocess
    PATH doesn't include the directory containing `node`, npx fails to start.
    We force-include the standard Node install locations on macOS.
    """
    extra_paths = ["/usr/local/bin", "/opt/homebrew/bin"]
    current_path = os.environ.get("PATH", "")
    full_path = ":".join([*extra_paths, current_path])

    npx_cmd = shutil.which("npx", path=full_path) or "npx"

    env = {**os.environ, "PATH": full_path}

    return StdioServerParameters(
        command=npx_cmd,
        args=["-y", "@openbnb/mcp-server-airbnb", "--ignore-robots-txt"],
        env=env,
    )


_SERVER_PARAMS = _build_server_params()


async def search_accommodation(
    location: str,
    check_in: str,
    check_out: str,
    guests: int,
    max_price: float | None = None,
) -> list[dict]:
    """Search Airbnb for accommodation via MCP server.

    Starts the MCP server as a subprocess, calls airbnb_search, then shuts down.
    Returns up to 4 listings with prices, descriptions, and URLs.
    """
    logger.info(
        "Searching Airbnb: %s, %s to %s, %d guests",
        location, check_in, check_out, guests,
    )

    try:
        async with stdio_client(_SERVER_PARAMS) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                # List available tools to find the right one
                tools = await session.list_tools()
                tool_names = [t.name for t in tools.tools]
                logger.info("Airbnb MCP tools available: %s", tool_names)

                # Build search arguments
                search_args = {
                    "location": location,
                    "checkin": check_in,
                    "checkout": check_out,
                    "adults": guests,
                }
                if max_price is not None:
                    search_args["maxPrice"] = int(max_price)

                # Try common tool names
                search_tool = None
                for name in ["airbnb_search", "search", "search_listings"]:
                    if name in tool_names:
                        search_tool = name
                        break

                if not search_tool:
                    # Use the first available tool
                    search_tool = tool_names[0] if tool_names else None

                if not search_tool:
                    return [{"error": "No Airbnb search tool found in MCP server"}]

                result = await session.call_tool(search_tool, search_args)

                # Parse MCP result — content is a list of TextContent blocks
                raw_results: list = []
                for content_block in result.content:
                    if not hasattr(content_block, "text"):
                        continue
                    try:
                        parsed = json.loads(content_block.text)
                    except json.JSONDecodeError:
                        raw_results.append({"description": content_block.text})
                        continue

                    # @openbnb/mcp-server-airbnb wraps listings in
                    # {"searchResults": [...]}. Unwrap if present.
                    if isinstance(parsed, dict) and "searchResults" in parsed:
                        raw_results.extend(parsed["searchResults"])
                    elif isinstance(parsed, list):
                        raw_results.extend(parsed)
                    elif isinstance(parsed, dict):
                        raw_results.append(parsed)

                # Flatten each listing into something the agent can use directly
                listings: list[dict] = []
                for item in raw_results[:4]:
                    if not isinstance(item, dict):
                        continue
                    dsl = item.get("demandStayListing", {})
                    desc = dsl.get("description", {}).get("name", {})
                    name = (
                        desc.get("localizedStringWithTranslationPreference")
                        if isinstance(desc, dict)
                        else None
                    )
                    # Extract price (e.g. "$1,492 for 7 nights, originally $1,636")
                    sdp = item.get("structuredDisplayPrice", {})
                    price = (
                        sdp.get("primaryLine", {}).get("accessibilityLabel")
                        if isinstance(sdp.get("primaryLine"), dict)
                        else None
                    )
                    price_details = (
                        sdp.get("explanationData", {}).get("priceDetails")
                        if isinstance(sdp.get("explanationData"), dict)
                        else None
                    )
                    # Room layout & rating
                    sc = item.get("structuredContent", {})
                    layout = sc.get("primaryLine") if isinstance(sc, dict) else None
                    rating = item.get("avgRatingA11yLabel")

                    listings.append({
                        "id": item.get("id"),
                        "name": name or item.get("name", "Listing"),
                        "url": item.get("url"),
                        "badge": item.get("badges"),
                        "layout": layout,
                        "rating": rating,
                        "price": price,
                        "price_details": price_details,
                    })
                logger.info("Airbnb search returned %d listings", len(listings))
                return listings if listings else [{"message": f"No listings found in {location}"}]

    except FileNotFoundError:
        logger.error("npx not found — Node.js required for Airbnb MCP server")
        return [{"error": "Airbnb MCP server requires Node.js. Install Node.js 18+."}]
    except Exception as e:
        logger.error("Airbnb MCP search failed: %s", e)
        return [{"error": f"Airbnb search failed: {e}"}]
