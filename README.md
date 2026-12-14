# Pharmacy Analytics - Django (v2: accounts + AI Lab)

Dashboards (Sales, Products, Customers, Inventory, Suppliers) plus:

- **Accounts**: sign up, log in, log out. Every page requires a login (`LoginRequiredMiddleware`).
- **AI Lab** (`/ai/`): 30-day demand forecast, 14-day stockout early warning, model quality page, auto-generated reorder list (CSV).
- **Customer segments** (K-means on RFM, k=3, silhouette check) and **Anomalies** (DBSCAN: unusually large quantities, regular buyers who stopped).
- **Product segments** (K-means on units, selling days, recency; k chosen by silhouette), **Recommendations** (association rules with data-driven thresholds) and **Suspicious purchasing** (DBSCAN, with ✓/✗ manual review that computes validation precision).
- **Supplier orders**: one automatic purchase order per supplier (CSV, copy text, email draft). Run `python manage.py send_supplier_orders --dry-run` to build/send them by email (console backend by default, see `EMAIL_*` in settings).
- **Automation**: models retrain by themselves in the background when the CSV files change; the home page and the bell show the urgent restocks.

## Run locally

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000 and create an account on the sign-up page.
Optional: `python manage.py createsuperuser` to manage users at `/admin/`.
Optional: `python manage.py train_models` trains the models by hand (the first visit does it automatically, ~10 s).

## How the ML works

| Model | Target | Method |
|---|---|---|
| Demand forecast | daily revenue / units, next 30 days | 5 methods compared on 3 unseen 30-day windows; best one used |
| Stockout risk | does a product reach zero stock within 14 days? | weekly product snapshots, time-based train/validation/test split, Random Forest vs Gradient Boosting, threshold tuned for recall >= 0.80 |

Results are written to `insights/artifacts/results.json` (code: `insights/engine.py`).
Only ~7 months of sales (Oct 2024 - Apr 2025) exist, so forecast ranges are wide.

## Structure

```text
config/        settings (auth, sessions, middleware) and URLs
accounts/      login, signup, logout + animated templates
insights/      ML engine, AI Lab views/templates, train_models command
dashboard/     existing dashboards + shared shell (sidebar, alerts, account menu)
Data/          source CSV files
```
