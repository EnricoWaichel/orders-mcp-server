"""Read-only access to the orders workbook produced by order-email-automation."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError
from openpyxl import load_workbook


@dataclass
class OrderRow:
    order_id: str
    received: datetime | None
    customer: str
    email: str
    item_count: int
    total: float
    currency: str


class OrdersBook:
    def __init__(self, path: Path):
        self.path = path

    def _load(self):
        if not self.path.exists():
            raise ToolError(f"Orders workbook not found: {self.path}. Run order-email-automation first or set ORDERS_XLSX.")
        # Re-read on every call so the answers follow the latest automation run.
        wb = load_workbook(self.path, read_only=True, data_only=True)
        missing = {"Orders", "Items", "Review"} - set(wb.sheetnames)
        if missing:
            wb.close()
            raise ToolError(f"Workbook is missing sheet(s): {', '.join(sorted(missing))}")
        try:
            orders = [
                OrderRow(str(r[0]), r[1], r[2] or "", r[3] or "", int(r[4] or 0), float(r[5] or 0), r[6] or "")
                for r in wb["Orders"].iter_rows(min_row=2, values_only=True) if r[0]
            ]
            items = [r for r in wb["Items"].iter_rows(min_row=2, values_only=True) if r[0]]
            review = [r for r in wb["Review"].iter_rows(min_row=2, values_only=True) if r[0]]
        finally:
            wb.close()
        return orders, items, review

    @staticmethod
    def _in_range(row: OrderRow, start: date | None, end: date | None) -> bool:
        if not (start or end):
            return True
        if row.received is None:
            return False
        d = row.received.date()
        return (start is None or d >= start) and (end is None or d <= end)

    def summary(self, start: date | None = None, end: date | None = None) -> dict:
        orders, items, _ = self._load()
        selected = [o for o in orders if self._in_range(o, start, end)]
        by_currency: dict[str, dict] = defaultdict(lambda: {"orders": 0, "revenue": 0.0})
        for o in selected:
            by_currency[o.currency]["orders"] += 1
            by_currency[o.currency]["revenue"] += o.total
        for v in by_currency.values():
            v["revenue"] = round(v["revenue"], 2)
            v["average_order"] = round(v["revenue"] / v["orders"], 2)
        customers = {o.email or o.customer for o in selected}
        return {
            "period": {"start": start.isoformat() if start else None, "end": end.isoformat() if end else None},
            "order_count": len(selected),
            "unique_customers": len(customers),
            "by_currency": dict(by_currency),
            "note": "Revenue is not converted between currencies.",
        }

    def top_products(self, limit: int = 5) -> list[dict]:
        _, items, _ = self._load()
        qty: dict[str, int] = defaultdict(int)
        revenue: dict[str, float] = defaultdict(float)
        for _, name, q, _, line_total in items:
            qty[name] += int(q or 0)
            revenue[name] += float(line_total or 0)
        ranked = sorted(qty, key=lambda n: (-qty[n], -revenue[n], n))[: max(1, limit)]
        return [{"product": n, "units": qty[n], "revenue": round(revenue[n], 2)} for n in ranked]

    def find_orders(self, query: str) -> list[dict]:
        orders, items, _ = self._load()
        q = query.strip().lower()
        lines = defaultdict(list)
        for oid, name, q_, unit, _ in items:
            lines[oid].append({"item": name, "qty": q_, "unit_price": unit})
        found = [o for o in orders if q and (q in o.order_id.lower() or q in o.customer.lower() or q in o.email.lower())]
        return [
            {"order_id": o.order_id, "received": o.received.isoformat() if o.received else None,
             "customer": o.customer, "email": o.email, "total": o.total, "currency": o.currency,
             "items": lines.get(o.order_id, [])}
            for o in found
        ]

    def needs_review(self) -> list[dict]:
        _, _, review = self._load()
        return [{"order_id": r[0], "source": r[1], "issue": r[2]} for r in review]
