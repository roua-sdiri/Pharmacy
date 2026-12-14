from django.core.management.base import BaseCommand

from insights import engine


class Command(BaseCommand):
    help = "Train the demand-forecast and stockout-risk models and write insights/artifacts/results.json"

    def handle(self, *args, **options):
        if not engine.data_available():
            self.stderr.write(self.style.ERROR(f"CSV files not found in {engine.DATA_DIR}"))
            return
        self.stdout.write("Training models (this takes a few seconds)...")
        res = engine.train_all()
        f, s = res["forecast"]["metrics"]["revenue"], res["stockout"]["metrics"]
        self.stdout.write(self.style.SUCCESS(
            f"Done in {res['meta']['seconds']}s | forecast: {f['best']} (MAE gain {f['gain_pct']}% vs average) | "
            f"stockout: {res['stockout']['model']} recall={s['recall']} precision={s['precision']} F1={s['f1']} AUC={s['auc']}"))
