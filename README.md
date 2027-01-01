# Tirupati Hotel Revenue Optimization

Tirupati RevAI is a loopback demo for 50 rooms across four tiers. It combines an IST-based 30-day pricing forecast with booking, check-in, rate controls and an immutable audit log. The five React screens use the checked-in [Stitch layouts](design/). [MASTER_BUILD.md](MASTER_BUILD.md) records the architecture, acceptance fixtures and verification results.

**[Open the hosted Vercel demo](https://tirupati-revenue-demo.vercel.app/).** The hosted app uses a fixed synthetic forecast dated 2026-12-30. It provides the Overview, What-If controls, CSV export, rate explanations and the Guest calendar. Use the connected loopback setup below for live Supabase bookings, check-in, model training, rate publication and reset. The public deployment has no Supabase server credentials. It was deployed via Vercel MCP file upload and does not auto-deploy from GitHub.

GitHub Actions runs backend tests and the frontend tests and build on pull requests and pushes to `main`. For automatic deployment, connect the existing Vercel project to this repository after the hosted configuration reaches `main`. Set `main` as the Production Branch, `frontend` as the Root Directory, Node.js 24, and allow source files outside the root directory so Vite can read `design/`. Vercel can then build pull request previews and deploy `main` to production.

## Start from a clean checkout

Use Python 3.11 or 3.12 and Node.js 22.12 or newer. From the project root, start FastAPI in PowerShell.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt python-dotenv httpx
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
~~~

In another terminal, start the frontend.

~~~powershell
cd frontend
npm ci
npm run build
npm run preview
~~~

Open [Executive Overview](http://127.0.0.1:4173/), [Admin Control Center](http://127.0.0.1:4173/admin), [Guest Booking Simulator](http://127.0.0.1:4173/book), [Check-In & Arrival Calendar](http://127.0.0.1:4173/admin/check-in), or [FastAPI docs](http://127.0.0.1:8000/docs). Open **AI Rate Explainability** from a date in the pricing table. The included model runs offline with an empty-inventory forecast. Bookings and rate writes require Supabase.

## Connect Supabase

Apply the [numbered migrations](supabase/migrations/) in order on a new demo database. For a connected run, put `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in the ignored `backend/.env.local` and restart FastAPI with the env file.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --env-file backend/.env.local
~~~

For Realtime, set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` in the ignored `frontend/.env.local`, then rebuild and restart preview. The browser receives empty notifications and refetches through FastAPI. Polling covers disconnected and unconfigured clients. Keep the server key on the backend and both servers on loopback. A public deployment requires guest and admin authentication and authorization.

To initialize a **fresh disposable Supabase database**, apply the migrations first and use an env file with that project's URL and server key. The seed creates 30 IST dates across all four tiers and three Standard bookings for the Flash Rush fixture. Rerunning reports the same generation without changing it. An unseeded database with existing demo data is rejected.

~~~powershell
.\.venv\Scripts\python.exe -m backend.scripts.seed_supabase --env-file backend/.env.local
~~~

## Walk through the demo

1. On a **disposable demo database**, use **Reset Demo Data**. It archives the previous operational state, preserves the audit log, restores base rates in Co-Pilot, and selects the seeded Standard Flash Rush date 21 days out. Add a 40% event for today's IST date in **Local Event Injector**, then return to the overview.
2. Open **Executive Overview** and compare projected RevPAR for fixed and AI rates. In **Admin Control Center**, select **Auto-Pilot** and run **Simulate Flash Rush (+25% Bookings)** on the prepared date. Open that date in **AI Rate Explainability** and show the velocity driver.
3. Open the **Guest Booking Simulator**. Book a Deluxe room for three guests and point out the ₹800 nightly extra-person fee. In **Live Bookings**, cancel the reservation and confirm the Guest tab recovers availability.
4. Open today's Standard row in **AI Rate Explainability**. Show how **Conflict Override** reduces event pressure when pickup is behind pace and how the ₹1,950 floor bounds the recommendation.

Before the V2 pricing update, two clean-checkout browser runs took **23.9 seconds each** after fixture preparation, without narration, using disposable PostgreSQL and five-second refresh polling. The [stage timings and verification notes](MASTER_BUILD.md#phase-4--integration-and-presentation) include the test scope.

The Guest pricing calendar uses the same published rates and availability as Booking Summary. Select check-in and an exclusive checkout date, or use the lowest-priced available three-night window. The booking summary adds the applicable per-night extra-guest charge. The calendar can also be queried at `GET /api/calendar-prices?tier=Deluxe`.

The optional local MCP server provides quote, rate-explanation and confirmed-booking tools through the same FastAPI instance. Install the `mcp` Python SDK in the MCP environment and start `python -m backend.mcp_server` as a stdio server. Use a trusted local client, and confirm the exact quote before submitting a booking. FastAPI retains the server credentials.

## Pricing and verification

Physical availability equals capacity minus booked rooms. Effective occupancy discounts booked rooms by each tier's cancellation estimate. Rate recommendations add the signed demand, pace, competitor and event adjustments to the base rate, then apply tier bounds. Auto-Pilot and Sync All skip locked rows, use a ₹50 minimum change and cap each step at 15%. Guest quotes use published rates and confirmed bookings preserve the quoted nightly rate. Revenue projections add contracted revenue to expected remaining room revenue. RevPAR divides projected room revenue by available room-nights.

**Export CSV** uses the selected room tier and What-If slider values. Sum the nightly revenue and uplift columns for the displayed period. Scenario RevPAR is total scenario revenue divided by the sum of nightly capacity.

The V2 forecast smooths booking velocity and applies room-tier gaps to recommendations. Publication still applies the individual row lock, bounds and 15% limit. **Model forecast factors** in the explainability drawer shows SHAP contributions in rooms. The rupee breakdown shows the separate rate adjustments.

## Monte Carlo evaluation

The [synthetic input snapshot](frontend/api/demo-snapshot.json) covers 30 IST dates and 1,500 room-nights. Run 10,000 paired trials per scenario using seed 2027. The [full expected output](fixtures/monte-carlo-results.json) includes net revenue, occupancy, RevPAR, contribution, and estimated operating profit. The [test fixtures](backend/tests/test_monte_carlo.py) expect zero paired uplift for identical rates and no occupancy above capacity.

~~~powershell
.\.venv\Scripts\python.exe -m backend.scripts.monte_carlo --trials 10000 --seed 2027
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -p test_monte_carlo.py
~~~

| Scenario | Demand multiplier / elasticity | Static net revenue | Dynamic net revenue | Static estimated profit | Dynamic estimated profit | Profit change (P5–P95) | Chance dynamic profit is higher |
|---|---|---:|---:|---:|---:|---:|---:|
| Conservative | 0.85× / 0.75 | ₹15,90,079 | ₹15,07,961 | ₹7,08,741 | ₹5,74,719 | −₹1,34,021 (−₹2,15,200 to −₹50,981) | 0.48% |
| Reference | 1.00× / 1.20 | ₹19,29,705 | ₹20,16,803 | ₹10,48,688 | ₹10,47,494 | −₹1,194 (−₹1,17,651 to +₹1,19,154) | 48.47% |
| Strong demand | 1.15× / 1.50 | ₹22,64,595 | ₹25,25,115 | ₹13,82,005 | ₹15,27,002 | +₹1,44,997 (−₹6,885 to +₹3,00,670) | 94.21% |

Each pair shares the demand, elasticity, cancellation and cost draws. The model applies capacity before cancellation and uses expected occupied nights conditional on each draw. It assumes variable costs of ₹850, ₹700 and ₹600 per occupied night, respectively, and ₹6,00,000 of fixed overhead per 30-day period. Cancellation probability shifts by +3, 0 and −2 percentage points from the tier defaults. All assumptions are synthetic. Estimated profit excludes taxes, commissions, financing, and other unmodeled costs. The results compare prescribed rates with base rates and are not a claim of hotel performance.

For model reproduction, run the commands below from the project root. The synthetic forecast's festival dates are illustrative. Download the historical sample in Admin or from [the CSV endpoint](http://127.0.0.1:8000/api/sample-csv). Uploads use `date,room_type,occupancy,price`, with occupancy as a percentage and at least 90 dates per tier.

~~~powershell
.\.venv\Scripts\python.exe -m backend.ml.train --as-of 2026-12-30 --output fixtures/model
.\.venv\Scripts\python.exe -m backend.scripts.dry_run --as-of 2026-12-30
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests
.\.venv\Scripts\python.exe -m unittest discover -s backend/integration
cd frontend
node --test
~~~
