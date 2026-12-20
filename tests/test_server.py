import asyncio
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from mcp import Client, StdioServerParameters
from openpyxl import Workbook

from orders_mcp.server import build_server

ROOT = Path(__file__).resolve().parent.parent


def make_book(path: Path) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    orders = wb.create_sheet("Orders")
    orders.append(["Order ID", "Received", "Customer", "Email", "Items", "Total", "Currency", "Source"])
    orders.append(["MC-1", datetime(2026, 12, 1, 9), "Jane Doe", "jane@example.com", 3, 43.0, "USD", "a.eml"])
    orders.append(["MC-2", datetime(2026, 12, 10, 9), "Carlos Lima", "carlos@example.com", 4, 100.0, "USD", "b.eml"])
    orders.append(["MC-3", datetime(2026, 12, 15, 9), "Jane Doe", "jane@example.com", 2, 25.0, "USD", "c.eml"])
    orders.append(["MC-4", datetime(2026, 12, 16, 9), "Priya Shah", "priya@example.com", 0, 58.9, "EUR", "d.eml"])
    items = wb.create_sheet("Items")
    items.append(["Order ID", "Item", "Qty", "Unit price", "Line total"])
    items.append(["MC-1", "Ceramic Mug", 2, 12.5, 25.0])
    items.append(["MC-1", "Linen Napkin Set", 1, 18.0, 18.0])
    items.append(["MC-2", "Beeswax Candle", 3, 9.0, 27.0])
    items.append(["MC-2", "Walnut Serving Board", 1, 64.0, 64.0])
    items.append(["MC-3", "Ceramic Mug", 2, 12.5, 25.0])
    review = wb.create_sheet("Review")
    review.append(["Order ID", "Source", "Issue"])
    review.append(["MC-4", "d.eml", "no item lines found"])
    wb.save(path)


def data(result):
    assert not result.is_error, result.content
    if result.structured_content is not None:
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    return json.loads(result.content[0].text)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.book = Path(cls.tmp.name) / "orders.xlsx"
        make_book(cls.book)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def call(self, name, args=None, server=None):
        async def go():
            async with Client(server or build_server(self.book)) as client:
                return await client.call_tool(name, args or {})
        return asyncio.run(go())

    def test_lists_four_read_only_tools(self):
        async def go():
            async with Client(build_server(self.book)) as client:
                return await client.list_tools()
        tools = asyncio.run(go()).tools
        self.assertEqual(sorted(t.name for t in tools),
                         ["find_orders", "orders_needing_review", "sales_summary", "top_products"])
        self.assertTrue(all(t.annotations.read_only_hint for t in tools))

    def test_summary_all_and_date_range(self):
        s = data(self.call("sales_summary"))
        self.assertEqual((s["order_count"], s["unique_customers"]), (4, 3))
        self.assertEqual(s["by_currency"]["USD"], {"orders": 3, "revenue": 168.0, "average_order": 56.0})
        self.assertEqual(s["by_currency"]["EUR"]["revenue"], 58.9)
        s = data(self.call("sales_summary", {"start_date": "2026-12-05", "end_date": "2026-12-15"}))
        self.assertEqual(s["order_count"], 2)

    def test_bad_date_is_a_tool_error(self):
        result = self.call("sales_summary", {"start_date": "15/12/2026"})
        self.assertTrue(result.is_error)
        self.assertIn("2026-12-01", result.content[0].text)

    def test_top_products(self):
        top = data(self.call("top_products", {"limit": 2}))
        self.assertEqual(top, [{"product": "Ceramic Mug", "units": 4, "revenue": 50.0},
                               {"product": "Beeswax Candle", "units": 3, "revenue": 27.0}])

    def test_find_orders_by_name_and_email(self):
        self.assertEqual([o["order_id"] for o in data(self.call("find_orders", {"query": "jane"}))], ["MC-1", "MC-3"])
        found = data(self.call("find_orders", {"query": "CARLOS@"}))
        self.assertEqual(len(found[0]["items"]), 2)
        self.assertEqual(data(self.call("find_orders", {"query": "nobody"})), [])

    def test_review_list(self):
        self.assertEqual(data(self.call("orders_needing_review")),
                         [{"order_id": "MC-4", "source": "d.eml", "issue": "no item lines found"}])

    def test_missing_workbook_is_a_tool_error(self):
        server = build_server(Path(self.tmp.name) / "missing.xlsx")
        result = self.call("sales_summary", server=server)
        self.assertTrue(result.is_error)
        self.assertIn("ORDERS_XLSX", result.content[0].text)  # the model sees a useful message

    def test_runs_over_stdio_like_a_real_client(self):
        params = StdioServerParameters(command=sys.executable, args=["-m", "orders_mcp"],
                                       cwd=str(ROOT), env={"ORDERS_XLSX": str(self.book)})

        async def go():
            async with Client(params) as client:
                return await client.call_tool("top_products", {"limit": 1})
        self.assertEqual(data(asyncio.run(go()))[0]["product"], "Ceramic Mug")


if __name__ == "__main__":
    unittest.main()
