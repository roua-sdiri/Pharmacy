from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand

from insights import service


class Command(BaseCommand):
    help = "Build one purchase order per supplier from the stockout predictions and email it (use --dry-run to only print)."

    def add_arguments(self, parser):
        parser.add_argument("--lead", type=int, default=7, help="supplier lead time in days")
        parser.add_argument("--cover", type=int, default=14, help="days of demand to cover after delivery")
        parser.add_argument("--include-medium", action="store_true", help="also order medium-risk products")
        parser.add_argument("--to", help="send every order to this address instead of the supplier (for testing)")
        parser.add_argument("--dry-run", action="store_true", help="print the orders without sending anything")

    def handle(self, *args, **o):
        res = service.load_results()
        if not res:
            self.stderr.write("No results yet. Run: python manage.py train_models")
            return
        levels = ("out", "high", "medium") if o["include_medium"] else ("out", "high")
        orders = service.build_orders(res, o["lead"], o["cover"], levels)
        sent = 0
        for supplier, order in sorted(orders.items(), key=lambda kv: -kv[1]["cost"]):
            name = supplier or "(no supplier on record)"
            target = o["to"] or order["email"]
            lines = "\n".join(f"- {l['name']}: {l['qty']} units" for l in order["lines"])
            body = f"Hello {name},\n\nPlease prepare the following order:\n\n{lines}\n\nTotal: {order['units']} units.\nThank you."
            self.stdout.write(f"{name}: {len(order['lines'])} products, {order['units']} units -> {target or 'NO EMAIL'}")
            if o["dry_run"] or not target:
                continue
            EmailMessage("Purchase order", body, to=[target]).send()
            sent += 1
        self.stdout.write(self.style.SUCCESS(f"{len(orders)} orders built, {sent} emails sent" + (" (dry run)" if o["dry_run"] else "")))
