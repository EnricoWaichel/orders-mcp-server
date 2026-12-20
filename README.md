# Shop Orders MCP Server

Ask an AI assistant about your shop's sales in plain language:

> *"How much did we sell between Dec 5 and Dec 15?"* · *"What are our best sellers?"* ·
> *"Show me Jane's orders."* · *"Which orders need checking?"*

This is a [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server. It gives
Claude, or any MCP client, **read-only** access to the orders spreadsheet built by
[order-email-automation](https://github.com/EnricoWaichel/order-email-automation). The assistant answers from real data
instead of guessing, and it cannot change or delete anything.

```
Order emails ──► order-email-automation ──► orders.xlsx ──► this MCP server ──► Claude
```

## Tools

| Tool | What it answers |
|---|---|
| `sales_summary(start_date?, end_date?)` | Order count, unique customers, revenue and average order per currency, for any date range |
| `top_products(limit=5)` | Best sellers by units, with revenue |
| `find_orders(query)` | Orders by order ID, customer name or email (partial, case-insensitive), with their items |
| `orders_needing_review()` | Orders the automation flagged for a human (totals that don't add up, missing items) |

Every tool is marked `readOnlyHint`. The workbook is re-read on every call, so answers follow
the latest automation run. Bad input, such as a date in the wrong format or a missing file,
comes back as a clear error message the assistant can act on.

## Setup

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Windows (macOS/Linux: .venv/bin/pip)
```

By default the server reads `../order-email-automation/output/orders.xlsx` (both repos cloned side by side).
Point it elsewhere with the `ORDERS_XLSX` environment variable.

### Use it in Claude Code

```bash
claude mcp add shop-orders --env ORDERS_XLSX=/path/to/orders.xlsx -- /path/to/.venv/Scripts/python -m orders_mcp
```

### Use it in Claude Desktop

Add this to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "shop-orders": {
      "command": "C:/path/to/orders-mcp-server/.venv/Scripts/python.exe",
      "args": ["-m", "orders_mcp"],
      "cwd": "C:/path/to/orders-mcp-server",
      "env": { "ORDERS_XLSX": "C:/path/to/orders.xlsx" }
    }
  }
}
```

## Tests

```bash
.venv/Scripts/python -m unittest -v
```

There are 8 tests. They check every tool against a fixture workbook through an in-process MCP
client, check that errors are readable, and launch the server over **stdio** the way a real
client does.

## Built with

Python 3.13 · official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) 2.x (`MCPServer`) · openpyxl

## Adapting it to a client

The same pattern works for any business data a team keeps in spreadsheets, a database or an
API: inventory, bookings, support tickets, invoices. Swap `data.py` for the client's data
source and keep the tools small, read-only by default, and well described.
