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

To enable Realtime, set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` in `frontend/.env.local` and rebuild the frontend. Use the project's publishable key, which starts with `sb_publishable_`. Browser notifications contain no records and trigger a refetch through FastAPI. Snapshots refresh after reconnect and use five-second polling while the channel is unavailable.

1. In `/docs`, call `POST /api/quotes` with a tier name, check-in and checkout dates in the current 30-day IST window, and a guest count. A three-guest Deluxe quote includes ₹800 per night in extra-person charges.
2. Call `POST /api/bookings` with the same inputs, the quote's `versions` and `total`, and a new UUID as `request_key`. Retry with the same values if the response is lost. A stale quote or sold-out night returns 409.
3. Call `POST /api/bookings/{id}/cancel` with the returned booking ID. Retrying cancellation returns the same status without releasing another room.

Quotes initialize missing stay dates at base rate. Confirmation and cancellation update inventory and append nightly audit records in Supabase.

With Supabase configured, `/api/pricing`, `/api/overview` and `/api/export.csv` read a fresh 120-row inventory snapshot. Recommendations use net pickup over one hour, 24 hours and seven days, along with a synthetic baseline for the same tier, weekday and lead time. For stays at least 20 days away, an early-rush adjustment can raise the recommendation when both on-the-books rooms and pickup are ahead of pace. The overview adds contracted room revenue to both projections and applies each strategy's rate only to remaining demand. The booking quote continues to use the published rate.

### Publish or lock a nightly rate

1. Read `GET /api/pricing` and select a tier and stay date. Copy the row's `version`, including `null` when the date has no saved row.
2. In `POST /api/pricing/apply`, send `tier`, `stay_date`, `version` and the row's `recommended_rate`. The response includes the published rate, new row version and audit ID when a change is made.
3. To lock or unlock a date, send `tier`, `stay_date`, `version` and a `locked` boolean to `PATCH /api/pricing/lock`. Refresh pricing after a 409 for a stale recommendation, row version or locked date.

New quotes use the published rate. Existing bookings retain their nightly snapshots. Without either Supabase environment variable, the forecast endpoints use the offline model snapshot. Automatic publication and Realtime remain pending.

In **Admin Control Center**, **Sync All to AI Recommended** publishes eligible changes across all four tiers and the current 30-day horizon. The API accepts up to 120 distinct rows with their observed versions and recommendations. Supabase skips locked, stale, and below-threshold rows, limits each move to 15% of its current rate within the tier's bounds, and records each successful change under one audit correlation ID. The response lists the outcome of each row.

Run the publication API checks after installing backend dependencies with `python -m unittest discover -s backend/integration -p test_rate_publication.py -v`.

## Run the connected React demo

Start FastAPI on `127.0.0.1:8000` as above. From `frontend/`, install the pinned dependencies with `npm ci` and start `npm run dev`. Open the loopback URL printed by Vite and visit `/book` or `/admin`. For a production build served locally, use `npm run build` and `npm run preview`.

Both screens use the same FastAPI origin. They refetch after changes and poll every five seconds across tabs. Guest data includes published rates and availability. Rate and booking writes require a connected backend and validate against Supabase when submitted. Configure the Supabase key in the FastAPI process only.

The loopback demo uses typed JSON requests, a trusted host list, cross-origin write checks, and service-role-only database writes. Keep both servers on loopback. A public deployment requires guest and admin authentication and authorization.

To run the API boundary checks, install `httpx==0.28.1` in the development environment and run `python -m unittest discover -s backend/integration -v`.

The React screens compile the checked-in Stitch export under `design/`: Executive Overview at `/`, Admin Control Center at `/admin`, Check-In & Arrival Calendar at `/admin/check-in`, Guest Booking Simulator at `/book`, and AI Rate Explainability at `/admin/explainability`. The browser loads the design fonts and photos locally. Prototype scripts and inline event handlers are excluded from the build. The original chart supports pointer and keyboard inspection, and the drawer and guest gallery retain their original section and caption layouts. Live dates, rates, fees, and recommendations replace the screenshot's sample data.

From `frontend/`, run `node --test tests/stitch-templates.test.js` to verify the Stitch chart, drawer, and gallery structure and confirm that prototype scripts and event handlers stay out of the compiled screens.

The Check-In & Arrival Calendar and Live Bookings read the same Supabase roster. Check In is available for confirmed same-day IST arrivals and records an audit entry without consuming a second room. Cancel Booking restores inventory for confirmed bookings. The Immutable Audit Log shows persisted events in IST. These operations require the configured loopback backend.

Guest names and phone numbers remain local to the booking confirmation. The roster shows “Demo guest” and room tier without assigning a physical key.

In **Local Event Injector**, choose **Add Event**, enter the date range and a demand boost, and save. Overlapping boosts add up to a maximum of 100% of forecast remaining demand. In **Competitor Rate Editor**, choose the room tier and stay date, then enter a nightly rate and press Enter or leave the field to save. The recommendation uses the median of recorded competitor rates and caps the competitor contribution at 15% of base. Both panels record audit entries and refresh recommendations. Guest quotes continue to use published rates.

### Historical CSV Upload

Use **Download Sample CSV** for the full training example. Upload a UTF-8 file with the exact headers `date,room_type,occupancy,price`, at least 90 historical dates per tier, and at most 2 MiB or 15,000 rows. Occupancy is a percentage from 0 to 100. The preview shows coverage and gaps by tier, held-out XGBoost and weekday-baseline errors, and forecast occupancy at the tier base rate.

Choose **Activate Model** after reviewing the candidate. The active model changes only after successful activation. Candidate artifacts and the active pointer live in the ignored `.model-runs/` directory on the API host. Set `TIRUPATI_MODEL_STORE` to use another local directory. Uploaded CSV contents are not retained. The daily model uses calendar and price observations for training. The pricing engine still reads actual hourly pickup when connected.

### Simulate Flash Rush

Select the tier and **Flash Rush date** in Admin Control Center. **Simulate Flash Rush (+25% Bookings)** adds one-night demo reservations equal to 25% of confirmed bookings for that tier and date, rounded up. It adds one if there are no confirmed bookings and rooms remain. Capacity limits the actual count. The rate table refreshes, and Flash Rush bookings and the summary event appear in **Live Bookings** and **Immutable Audit Log**.

The control requires the connected Supabase backend. Retries reuse the request key and cannot add the same batch twice. The new bookings count toward the usual velocity rule, which still requires two net room bookings in the last hour. Review recommendations before publishing in Co-Pilot.

## Review changes

Submit development changes from a topic branch in a pull request targeting `main`. Run the pricing unit tests, backend integration tests, and frontend Stitch template tests described above. The connected-pricing regression test uses the saved model and a simulated inventory snapshot without Supabase credentials.
