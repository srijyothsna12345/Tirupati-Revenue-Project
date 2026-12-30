# Tirupati Hotel Revenue Optimization

Open this folder in VS Code or Codex. Read [MASTER_BUILD.md](MASTER_BUILD.md) for the target architecture and acceptance criteria.

## Run the existing demonstration

Open [demo/index.html](demo/index.html) directly in a browser. No installation is required. See [demo instructions](demo/README.txt). The local simulator uses 48 rooms and a different CSV format. Keep it as a reference while developing the 50-room system.

## Start development

- backend/app/services/pricing.py implements the target seed tiers, nightly charges, occupancy buffer and publishing limits.
- backend/tests contains runnable standard-library tests. From this folder run the following command with Python 3.11 or newer.

~~~powershell
python -m unittest discover -s backend/tests -v
~~~

On the original Windows machine you can also use the installed Anaconda interpreter.

~~~powershell
& "$HOME/anaconda3/python.exe" -m unittest discover -s backend/tests -v
~~~

- design contains the original five Stitch screens with HTML and reference images. frontend/public/images contains the seven guest photos.
- frontend/src, backend/ml, backend/scripts, backend/app/routes, backend/app/schemas, fixtures and supabase/migrations are scaffolding for upcoming work. No connected server or React app is configured yet.
- Keep local secrets out of version control. The offline demo and tests need no keys.

## Next milestone

Follow phase 1 of MASTER_BUILD.md. Generate 24 months of deterministic data, train and evaluate XGBoost, then implement the remaining pricing drivers and the 120-row dry run. Preserve the offline demo until the connected flow passes integration tests.

## Generate synthetic history

Run from the project root with Python 3.11 or later.

~~~powershell
python -m backend.ml.generate_data --as-of 2026-12-30 --output fixtures/history.csv
~~~

The sample covers 730 days and four tiers. It models weekends, summer, monsoon and fixed national holidays. Festival inputs and lead-time snapshots are pending. The connected pricing module also exposes a recommendation with signed rupee adjustments.

## Train and run the connected forecast

Install the forecasting dependencies into your Python environment, then run these commands from the project root.

~~~powershell
python -m pip install -r backend/requirements.txt
python -m backend.ml.train --as-of 2026-12-30 --output fixtures/model
python -m backend.scripts.dry_run --as-of 2026-12-30
~~~

The saved model uses 24 months of simulated booking snapshots. Festival dates are illustrative and recur on fixed dates for the simulation. Metrics use the final 30 stay dates, with the preceding 30 reserved for validation. The dry run assumes empty live inventory and returns 120 rows with SHAP contributions and a separate rate ledger. The browser demo still uses its existing local model.

## Run the Phase 2 forecast API

Install the dependencies above and run from the project root.

~~~powershell
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
~~~

Open http://127.0.0.1:8000/docs to explore health, pricing, tier-filtered overview, forecast export and sample history. The API loads the included model and calculates the horizon with the IST date. In offline mode, the projection assumes empty inventory and runs without Supabase credentials.

The [core migration](supabase/migrations/20261230104435_core.sql) is applied to the AI Hotel Revenue Optimization Supabase project (`ebjmoyktukhjfariugnk`). It creates seven tables with row-level security and seeds four tiers with 50 rooms.

## Try connected bookings

The [booking migration](supabase/migrations/20261230105422_booking_transactions.sql) is applied to the same project. Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in the API process environment, then start the API on `127.0.0.1` as above. Keep the key server-side. The API reads environment variables directly.

1. In `/docs`, call `POST /api/quotes` with a tier name, check-in and checkout dates in the current 30-day IST window, and a guest count. A three-guest Deluxe quote includes ₹800 per night in extra-person charges.
2. Call `POST /api/bookings` with the same inputs, the quote's `versions` and `total`, and a new UUID as `request_key`. Retry with the same values if the response is lost. A stale quote or sold-out night returns 409.
3. Call `POST /api/bookings/{id}/cancel` with the returned booking ID. Retrying cancellation returns the same status without releasing another room.

Quotes initialize missing stay dates at base rate. Confirmation and cancellation update inventory and append nightly audit records in Supabase.

With Supabase configured, `/api/pricing`, `/api/overview` and `/api/export.csv` read a fresh 120-row inventory snapshot. The recommendation refreshes on the next request using current occupancy, pickup over the previous hour and the synthetic booking curve. The overview adds contracted room revenue to both projections and applies each strategy's rate only to remaining demand. The booking quote continues to use the published rate.

Without either Supabase environment variable, the forecast endpoints use the offline model snapshot. Automated rate publication, Realtime and the React client remain pending.

## Review changes

Open a pull request from a topic branch into `main` for each development change. Run the unit tests above and, after installing the backend dependencies, run the connected pricing regression checks.

~~~powershell
python -m unittest discover -s backend/integration -v
~~~

The regression checks use the included model and a simulated inventory snapshot without Supabase credentials.
