"""MCP server that lets an AI assistant answer questions about a shop's orders."""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .data import OrdersBook

DEFAULT_BOOK = Path(__file__).resolve().parents[2] / "order-email-automation" / "output" / "orders.xlsx"
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)


def _date(value: str | None, field: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ToolError(f"{field} must be a date like 2026-12-01, got {value!r}") from None


def build_server(book_path: Path | None = None) -> MCPServer:
    book = OrdersBook(Path(book_path or os.environ.get("ORDERS_XLSX") or DEFAULT_BOOK))
    server = MCPServer(
        name="shop-orders",
        version="1.0.0",
        instructions=(
            "Read-only access to the shop's orders spreadsheet. Use sales_summary for totals, "
            "top_products for best sellers, find_orders to look up a customer or order, and "
            "orders_needing_review for orders a human should check. Never invent numbers."
        ),
    )

    @server.tool(annotations=READ_ONLY)
    def sales_summary(start_date: str | None = None, end_date: str | None = None) -> dict:
        """Order count, unique customers and revenue per currency, optionally for a date range (YYYY-MM-DD, inclusive)."""
        return book.summary(_date(start_date, "start_date"), _date(end_date, "end_date"))

    @server.tool(annotations=READ_ONLY)
    def top_products(limit: int = 5) -> list[dict]:
        """Best-selling products by units sold, with revenue."""
        return book.top_products(limit)

    @server.tool(annotations=READ_ONLY)
    def find_orders(query: str) -> list[dict]:
        """Find orders by order ID, customer name or customer email (case-insensitive, partial match)."""
        return book.find_orders(query)

    @server.tool(annotations=READ_ONLY)
    def orders_needing_review() -> list[dict]:
        """Orders the automation flagged for a human to check (totals that don't add up, missing items...)."""
        return book.needs_review()

    return server


def main() -> None:
    build_server().run()  # stdio transport


if __name__ == "__main__":
    main()
