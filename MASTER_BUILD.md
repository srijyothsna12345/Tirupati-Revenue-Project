# MASTER_BUILD.md — AI-Based Hotel Revenue Optimization

**Tirupati flagship · 50 rooms · 30-day planning horizon · Asia/Kolkata · INR**

Build an interview-ready hotel revenue engine that forecasts demand, recommends nightly prices, explains each decision, and shows the projected difference from static pricing. Target a 2–3 day prototype. Keep the location profile configurable.

## Architect Upgrades & Refinements

- Preserve the existing offline demo as a working reference. Build the connected application alongside it.
- Separate recommended, published and booked rates. A model update must never change an existing guest's bill.
- Use transactional reservations and per-night price snapshots to prevent overselling and preserve multi-night totals.
- Explain demand with TreeSHAP and explain price adjustments with a separate rupee ledger. Reconcile each independently.
- Compare both strategies against the same demand assumptions. Report projected uplift separately from realized revenue.
- Version datasets and models. Reject invalid imports without replacing the last working forecast.

## 1. Scope and starting point

The existing index.html uses browser storage, ridge regression, hash routes and 48 rooms. It is a separate demonstration. The following specification defines the target build. Its 50-room preset and CSV schema follow the architecture brief. Do not silently import the old browser state or reuse its example KPIs.

| Layer | Target |
|---|---|
| API | Python 3.11+, FastAPI, Pydantic, pytest |
| Persistence | Supabase Postgres, SQL migrations, Realtime |
| Forecasting | XGBoost regression, SHAP TreeExplainer, pandas |
| Interface | React, TypeScript, Vite, Tailwind CSS, Recharts |
| Testing | pytest, API integration tests, Playwright |

Keep this a private simulation using fictional guests. Exclude payment processing, production authentication, billing and external booking channels. Bind the API locally. Keep privileged Supabase credentials on the server. Require access controls before any public deployment.

### Current build status

**Current phases:** Phase 2 API and persistence, and Phase 3 connected interface.

| Phase | Implemented and verified | Still open |
|---|---|---|
| 1 — Forecasting and pricing | Synthetic history, saved XGBoost model and evaluation metrics, SHAP explanations, a 120-row IST dry run, and pricing unit tests. | Complete the full pricing and edge-case test matrix in the Phase 1 gate below. |
| 2 — API and persistence | Applied Supabase migrations for four tiers and 50 rooms through `20261230165536_realtime_refresh.sql`. Versioned booking, early-pickup recommendations, manual and automatic rate publication, locks, IST check-in and audit queries are implemented. | Verify the full browser-to-Supabase flow with server credentials. Add the remaining admin APIs and a concurrent last-room test. |
| 3 — Connected interface | The five Stitch screens render in React. Guest booking, rate controls, Sync All, event and competitor editors, Historical CSV Upload, explainability, arrivals, Live Bookings, and Immutable Audit Log are wired to FastAPI. Supabase Realtime broadcasts trigger snapshot refreshes across tabs, with polling during reconnects. | Finish the remaining Stitch interactions and verify the complete connected walkthrough. |
| 4 — Integration and presentation | The one-minute walkthrough is specified below. | Verify reset, flash rush, the walkthrough, and cold start from a clean checkout. |

**Next implementation step:** Measure the hosted reset against the two-second target when a disposable Supabase database is available.

### Suggested repository

~~~text
backend/
  app/
    main.py
    routes/
    services/  # forecasting, pricing, reservations, reporting
    schemas/
  ml/          # generate_data.py, train.py, evaluate.py
  scripts/     # seed_supabase.py, dry_run.py
  tests/
  requirements.txt
frontend/
  public/images/
  src/
    api/
    components/
    pages/
    layouts/
  tests/
supabase/migrations/
fixtures/
.env.example
README.md
MASTER_BUILD.md
~~~

Create a reproducible dependency lock for both applications. Include setup commands, migration order and environment variable names in README.md. Never commit credentials or uploaded guest data.

## 2. Time, inventory and guest charges

Compute today and lead time using Asia/Kolkata on the server. Store instants as timestamptz and local stay dates as DATE. Send ISO dates and an explicit IST business date to the client. Refresh the horizon at IST midnight. Forecast today through today + 29 inclusive. Checkout may be today + 30. A stay occupies [check_in, check_out).

In React, use the API's business date for availability and lead days. Display timestamps with `Intl.DateTimeFormat` and `timeZone: "Asia/Kolkata"`. Treat date-picker values as calendar dates. Compute lead days as the difference between the stay date and the IST business date.

| Tier | Base ₹ | Floor ₹ | Ceiling ₹ | Rooms | Included / max guests | Extra ₹ per person per night | Cancellation estimate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Standard | 2,800 | 1,950 | 5,600 | 20 | 2 / 3 | 600 | 8% |
| Deluxe | 4,200 | 2,950 | 8,400 | 16 | 2 / 3 | 800 | 7% |
| Executive Family | 6,400 | 4,500 | 12,800 | 10 | 4 / 6 | 1,000 | 6% |
| Temple-View Suite | 9,500 | 6,800 | 19,000 | 4 | 2 / 4 | 1,500 | 5% |

Validate positive inventory, floor ≤ base ≤ ceiling ≤ 2 × base, included guests ≤ maximum, nonnegative fees and cancellation estimates of 5–10%. Reject inventory reductions below committed rooms on any affected date. Require explicit resolution of locked prices outside revised bounds.

~~~text
available = inventory - confirmed_and_checked_in_rooms
effective_occ = booked_rooms × (1 - cancellation_estimate) / inventory
extra_fee = max(0, guests - included_guests) × extra_person_fee × nights
stay_total = sum(snapshot_nightly_room_rates) + extra_fee
~~~

The buffer influences pricing only. Never offer more rooms than physically available. Reject invalid stays, excessive guest counts or any sold-out night. Price each night independently in integer rupees. Display the flat fee separately throughout the flow.

**Fixture:** Three guests in Deluxe at ₹4,200 and ₹4,600 pay ₹8,800 for the room and ₹1,600 in extra fees, totaling ₹10,400. A later price change leaves this total unchanged.

## 3. Demand data and model

### Tirupati profile

Generate 24 months of seeded daily data for every tier. Keep calendar inputs in a dated configuration file. Mark synthetic dates and proxies clearly. Do not imply a live TTD or transport connection.

- Model Friday–Sunday pilgrim peaks, April–June school holiday weekends, quieter mid-January and February weekdays, and monsoon dips.
- Include Brahmotsavam, Vaikunta Ekadashi, Ratha Saptami, Sankranti, Ugadi, Dussehra and Diwali. Model long weekends around Republic Day, Independence Day and Gandhi Jayanti.
- Use `darshan_release_window` to raise booking velocity around the simulated TTD ₹300 Special Entry Darshan quota release about three months before travel.
- Use `muhurtham_flag` for wedding demand concentrated in Executive Family and Deluxe. Apply `school_exam_trough` to family leisure demand on weekdays during the late-February and March exam window.
- Use `weather_disruption_index` from 0 to 1 to suppress walk-ins during severe weather. Use `transport_arrival_proxy` from 0.8 to 1.4 to model arrivals through Renigunta Junction and Tirupati Airport.
- Generate booking snapshots by lead time, rate offers, competitor prices, cancellations and net pickup. Store the data seed and business date.

### Forecast contract

XGBoost fits nonlinear interactions among festivals, weekends, lead time, pickup and competitor rates in a tabular model. Prophet is designed primarily for additive trend and seasonality. Use TreeSHAP to attribute each prediction to the inputs available at forecast time.

1. Predict final occupied rooms per tier and stay date at a reference rate. Treat observed occupied rooms as a capacity-limited proxy for demand. Keep uncapped synthetic demand separate for evaluation.
2. Use only features available at prediction time. Include calendar, tier, lead time, current pickup, booking pace, rate relative to base and market signals where available. Never supply realized final occupancy as an input to its own prediction.
3. Split chronologically by stay date. Reserve the final 30 days for evaluation and the preceding 30 for validation. Keep every snapshot of a stay date in the same fold.
4. Compare XGBoost against a same-weekday seasonal baseline. Report MAE in rooms and WAPE by tier and horizon. Return unavailable for zero denominators. Report weak results honestly.
5. Persist the model, feature order, training range, seed, dataset hash, validation scores and version. Build TreeExplainer against that exact model. Verify expected value plus SHAP contributions reproduces raw prediction within tolerance.
6. Produce 120 unique forecast rows. Clamp sellable occupancy to capacity. Show the observed bookings separately. Flag missing inputs and stale forecasts.

XGBoost supports interactions between lead time, calendar, pickup and market conditions. Prophet is a useful time-series comparison. Choose the model on measured performance and explanation quality.

### Import contract

Download a valid sample from the UI. Accept UTF-8 CSV with exactly these headers and occupancy measured as a percentage from 0 to 100.

~~~csv
date,room_type,occupancy,price
2025-01-01,Standard,75,2800
2025-01-01,Deluxe,62.5,4200
2025-01-01,Executive Family,60,6400
2025-01-01,Temple-View Suite,50,9500
~~~

Require historical ISO dates, known tier names, unique date/tier pairs and finite positive nightly room prices. Return row-level errors for missing values, duplicates and invalid ranges. The sample endpoint should provide the full training history. The four rows above illustrate syntax only.

Use a reduced calendar-and-price model for daily uploads lacking booking snapshots. Do not invent historical velocity. Keep live pickup in the pricing rules. Require sufficient coverage for the chosen validation split, with at least 90 distinct days per tier for this prototype. Preview coverage, gaps and evaluation metrics before promotion. Failed training leaves the active version unchanged.

The loopback API stores validated candidate artifacts and an atomic active-model pointer on its host. The preview uses the tier base rate. Uploads train a candidate and require a separate activation action. Raw CSV contents are discarded after processing. The daily model uses observed hourly pickup in the pricing rules when connected. It omits the weekday-and-lead-time booking-curve adjustments because daily history has no booking snapshots.

The offline demo uses date,room_type,rooms_sold,event_pct. Converting old data requires its original capacity and a separate source of nightly prices. Never interpret event_pct as price.

## 4. Pricing engine

Implement recalculate_prices(snapshot, model_version, policy_version). Keep the calculation deterministic and separate from publishing. The following initial coefficients are tunable simulation assumptions.

### Decision order

1. Calculate effective occupancy, forecast occupancy and lead days. Learn expected on-books occupancy from historical snapshots by tier and lead time. Use the same cancellation adjustment on both sides.
2. Compute pace_gap = effective_occ - expected_occ_at_lead. A gap of -0.20 means 20 percentage points behind pace.
3. Compute velocity_ratio = net_rooms_booked_last_hour / max(normal_rooms_per_hour, 0.25). Compare the same tier and comparable lead times. Recalculate on cancellation and when the rolling hour expires.
4. Use a smooth occupancy contribution of 0.40 × (effective_occ ^ 1.8 - 0.60 ^ 1.8). Add a forecast contribution of 0.30 × (forecast_occ - 0.65). Apply calendar signals once through the forecast.
5. At effective occupancy ≥ 90%, add 5–12% pressure to the next higher tier, scaling linearly up to 100% occupancy. Never move a confirmed reservation automatically.
6. Limit competitor pull to ±15% of base. Use half the relative difference between the recorded median competitor rate for the same tier and stay date and the tier base. With no observation for that tier and date, apply zero.
7. At velocity_ratio ≥ 2 with at least two net new bookings, add 10% of base even at 15–20% occupancy. Reassess after the window. Avoid repeatedly compounding identical signals.
   At 20+ days to check-in, compare on-the-books rooms to synthetic training snapshots for the same tier, weekday and lead time. When at least two rooms ahead of that curve, add 7% of base if net pickup reaches at least three rooms in 24 hours or five in seven days and is at least double normal for that window. Subtract cancellations from pickup. Apply the hourly boost alone if both rules qualify. Recompute from base as pickup expires, and keep the publication limits in step 10.
8. When pace_gap < -0.20, retain only 25% of positive calendar pressure. Estimate calendar uplift by comparing forecasts with and without event features. Log the removed amount as Reality-Check Damping. Keep genuine rush pressure separate.
   Manual local events boost forecast remaining demand by the sum of their percentages, capped at 100% and by physical capacity. Track their price contribution separately from the saved model's SHAP explanation. Apply the same pace damping to the added event pressure.
9. During days 0–7, apply a late adjustment of min(0, pace_gap) × (8 - lead_days) / 8 × 0.50. At 20+ days avoid discounts caused solely by low bookings. Hold base when no other signal justifies a change.
10. Sum adjustments against base and clamp to floor and ceiling. Round once, then clamp again. Ignore automatic changes under ₹50 and limit each automatic move to ±15% of the currently published rate. Hard bounds always win. Require explicit manual approval for larger changes within bounds.
11. In Co-Pilot, update recommendations only. In Auto-Pilot, publish eligible unlocked rates. Locked dates still show the latest recommendation. Sync All skips locks and reports the affected count. Prevent duplicate processing of the same event.

Record every adjustment, clamp, rounding difference and lock decision. The drawer must reconcile base plus signed rupee adjustments to recommendation, then show the published rate separately. SHAP values explain predicted rooms and must not be presented as rupees.

### Revenue comparison

Use the same inventory, existing contracted revenue, demand snapshot and forecast date in both strategies. Compare base rates with AI recommendations on remaining inventory only. Show published-rate projections separately when rates differ.

~~~text
remaining_demand = max(0, predicted_final_rooms_at_base - booked_rooms)
pickup(q) = min(available, remaining_demand × (q / base_rate) ^ (-elasticity))
projected_rooms(q) = booked_rooms + pickup(q)
room_revenue(q) = contracted_room_revenue + q × pickup(q)
RevPAR = total_room_revenue / available_room_nights_including_sold
ADR = total_room_revenue / occupied_room_nights
occupancy = occupied_room_nights / total_sellable_room_nights
uplift = dynamic_room_revenue - static_room_revenue
uplift_pct = uplift / static_room_revenue × 100
~~~

Use a configurable illustrative elasticity of 1.2 until calibrated. Exclude extra-person fees from room KPIs. Aggregate totals before division. Show unavailable for undefined ratios. Display negative uplift when it occurs. Never guarantee improved occupancy and revenue simultaneously.

## 5. Database and transaction design

Use UUID primary keys, foreign keys, check constraints and timestamps. Create the following migrations.

| Table | Essential columns and constraints |
|---|---|
| room_tiers | unique name, rates, inventory, included/max guests, flat fee, cancellation estimate |
| daily_prices | unique stay_date + room_tier_id, booked_rooms, forecast_rooms, live_rate, suggested_rate, locked, drivers_json, version, model_version |
| bookings | tier, check_in, check_out, guests, fee_total, total_amount, status, rush flag, unique request key |
| booking_nights | unique booking_id + stay_date, tier, booked_rate, fee_snapshot |
| local_events | title, type, start_date, end_date, demand_boost_pct, source |
| competitor_rates | unique competitor + tier + stay_date, rate, observed_at |
| audit_logs | timestamp, correlation_id, trigger, tier, stay_date, old/new rates, mode, driver_summary, prior_action_id |
| model_runs | dataset hash, feature schema, metrics, artifact location, active version |
| settings | business timezone, mode, policy version, demo seed and generation |

For booking, lock all affected daily rows in stable date/tier order within one Postgres transaction. Validate the quote version and availability, insert the reservation and nightly snapshots, update counts and append audit entries. Return 409 for stale quotes or insufficient inventory. Retry requests with the same idempotency key return the original result.

Cancel confirmed stays once, release each night once and recalculate affected tiers including spillover. Check-in changes status without decrementing inventory again. Reject invalid state transitions. Recompute from committed snapshots and reject stale writes using row versions.

The Realtime migration adds an empty Broadcast notification after writes to daily_prices, bookings and audit_logs. A topic-scoped receive policy lets the browser refetch authorized API snapshots on updates and reconnect. Clients have no channel send policy or write access to the source tables. Prohibit audit updates and deletes for application roles. Undo creates a compensating entry only if the rate version still matches. Reset creates a new demo generation and preserves prior audit records.

Reset Demo Data is connected through `20261230170112_reset_demo_generation.sql`. After confirmation, a single transaction archives the previous operational state, clears the live market inputs and restores 30 IST days of base rates in Co-Pilot. It seeds three Standard bookings for 21 days out and selects that date for Flash Rush. New pricing versions invalidate earlier quotes, and booking pickup counts only reservations in the active generation. Isolated database tests covered the reset and retry. The connected Supabase project has the migration and its existing data has been left in place.

Rate Undo is connected through `20261230170512_rate_publication_undo.sql`. The original Stitch toast offers Undo after an individual publication, and eligible rate changes in the Immutable Audit Log can reopen that toast. Undo covers manual, Sync All and Auto-Pilot publications recorded with a row version. It checks the current version, rate, lock, tier bounds and IST booking window before restoring the previous rate and appending a linked audit entry. Retries return the existing reversal. Older publications without a recorded row version remain visible in the audit log.

## 6. FastAPI contract

Use /api as the prefix below. Document payloads and example responses in OpenAPI. Return structured validation errors, request IDs, IST business date and version metadata where relevant.

| Method and path | Contract |
|---|---|
| GET /overview?tier=all | KPIs, curve, model status and assumptions |
| GET /pricing | 30 × 4 matrix with availability, rates, locks and explanations |
| POST /pricing/apply | Apply a versioned tier/date recommendation or approved override |
| POST /pricing/sync-all | Publish eligible pending rows and return skipped reasons |
| PATCH /pricing/lock | Set lock state for one date and tier |
| PATCH /admin/mode | Set co_pilot or auto_pilot |
| PATCH /tiers/{id} | Validate guardrails and recalculate |
| POST /quotes | Return nightly rates, flat fees, total and quote version |
| GET /bookings | Filter by arrival date, tier and status |
| POST /bookings | Confirm a quote using an idempotency key |
| POST /bookings/{id}/cancel | Release inventory and recompute |
| POST /bookings/{id}/check-in | Validate arrival date and record check-in |
| POST /events and DELETE /events/{id} | Add or remove a dated demand signal |
| PUT /competitors | Upsert dated competitor rates |
| POST /upload-csv and GET /sample-csv | Validate multipart history and download template |
| POST /model-runs/{id}/activate | Promote a validated model and refresh predictions |
| POST /what-if | Preview competitor_delta_pct and event_boost_pct without writes |
| GET /export.csv | Export selected tier, dates, scenario inputs and projections |
| POST /admin/flash-rush | Add simulated bookings to the selected tier/date |
| POST /admin/reset-demo | Restore deterministic synthetic state after confirmation |
| GET /audit-logs and POST /audit-logs/{id}/undo | Paginate history and safely reverse eligible changes |

Flash rush adds ceil(25% × confirmed bookings), capped by availability. For a zero-booking fixture, add one if available. Report actual additions. Seed a separate low-occupancy fixture with enough bookings to trigger the velocity threshold. A cancellation prompts recalculation. A lower rate depends on remaining pressure, locks and thresholds.

The Flash Rush control creates one-night, flagged bookings at the published nightly rate. Supabase serializes the tier/date update, records booking events for the normal pickup windows, and writes one summary audit entry per request key. The low-occupancy test uses three Standard bookings, one already within the last hour. One additional rush booking crosses the two-room threshold at 18.4% effective occupancy. Co-Pilot recalculates the recommendation while the published rate stays in place.

## 7. Screens and visual handoff

Use `code.html` and `screen.png` from `stitch_ai_hotel_revenue_dashboard.zip`, already extracted under `design/`, as the React and Tailwind visual reference. Carry over the Opaline and Talmo liquid-glass styling, including soft gradients, translucent panels, pill controls, dark active states and green indicators. Reuse the seven local guest images and populate the screens from FastAPI and Supabase.

| Stitch folder | Route or component | Required behavior |
|---|---|---|
| executive_overview | / | Four KPI cards, tier filters, static/dynamic toggle, CSV export, 30-day rate lines and occupancy bars |
| admin_control_center_admin | /admin | Editable rates, automation controls, configuration, bookings and history |
| check_in_calendar_admin_check_in | /admin/check-in | Date jump, arrival counts, pending and checked-in lists, check-in and cancellation |
| explainability_slide_over_drawer | RateDrawer | Signed drivers, SHAP factors, net adjustment, damping, caps and locks |
| guest_booking_simulator_book | /book | Separate guest layout, room cards, gallery, quote and simulation |

### Executive overview

Display projected uplift, RevPAR, ADR and occupancy. Use a solid recommended-rate line, dashed base-rate line and occupancy bars with separate labeled axes. Offer competitor change from −20% to +20% and event boost from 0% to 40%. Preview changes without modifying published rates, inventory or audit history. Export the displayed scenario. Provide a reset control.

### Admin control center

Provide Co-Pilot / Auto-Pilot, Sync All to AI Recommended with pending count, Simulate Flash Rush (+25% Bookings) and Reset Demo Data. Show date, demand tag, occupancy, live rate, suggestion, delta, Apply and Lock. Open the drawer from each row.

Include tier guardrails, event injector, competitor editor, CSV dropzone, Download Sample CSV, Live Bookings and Immutable Audit Log tabs. Show a bottom toast with tier, date, old/new rates, trigger and eligible Undo. Display Engine Live only after successful health and data checks. Show stale or disconnected status otherwise.

### Guest booking and arrivals

Keep /book free of admin navigation, competitor data and model details. Add a small Admin Portal link and reciprocal Guest View link. Show date and guest pickers, remaining availability, each nightly rate, separate flat fees and total. Use Peak Season, Limited Rooms and calculated Off-Peak Savings labels where applicable. Simulate Booking returns a confirmation ID. No payment is collected.

Support keyboard navigation, visible focus, accessible chart alternatives, drawer Escape/close behavior, mobile layouts and loading, empty, stale, error and sold-out states.

## 8. Build phases and release gates

### Phase 1 — Forecasting and pricing

- [ ] Generate deterministic history and train the model. Save metrics and SHAP artifacts.
- [ ] Implement pricing, projections and the contribution ledger as pure functions.
- [ ] Test floors, ceilings, flat fees, velocity, damping, spillover, cancellation buffers, rounding, locks and IST boundaries.

**Gate:** pytest passes. A dry run emits 120 unique rows with reconciled explanations and no impossible inventory counts.

### Phase 2 — API and persistence

Co-Pilot is the default and supports individual publication, rate locks and Sync All. Auto-Pilot publishes eligible recommendations after bookings, cancellations, market edits or rate unlocks affect a tier and date. It also recalculates the 30-day horizon after IST midnight and queues affected dates when booking or cancellation activity expires from the one-hour, 24-hour or seven-day pickup windows. The worker polls Supabase about every five seconds while the local API is running. The database checks pickup expiry approximately once a minute and resumes from a persisted checkpoint after downtime. Mode changes and demo resets start a fresh clock epoch. Both batch publication paths enforce the ₹50 minimum nudge, 15% step cap, tier bounds, locks and row versions. Successful publications consume their events and write audit entries. New quotes use the published rate and existing bookings keep their contracted rate.

Migration `20261231083736_auto_pilot_clock.sql` is applied. A disposable PostgreSQL run verified all three expiry windows and a 120-row IST rollover. A timed Standard publication capped ₹2,800 to ₹3,220 on an upward move and ₹2,380 on a downward move. A locked date stayed at ₹2,800 and repeat polls and publication retries produced no duplicate change. The hosted project stayed in Co-Pilot and no hosted reset or timed publication was run.

- [x] Add `backend/scripts/seed_supabase.py` to initialize an empty demo database idempotently using the IST business date. Two CLI runs against disposable PostgreSQL returned the same generation and identical persisted data: 120 rate rows across 30 IST dates, three Standard bookings and nightly records, and one seed audit entry. The seed RPC is applied to hosted Supabase and remains unused there.
- [ ] Implement the API contract, import validation and model promotion.
- [ ] Race two requests for the final room. Verify exactly one succeeds. Retry both booking and cancellation safely.

**Gate:** Demonstrate quote → booking → reprice → audit → cancellation in /docs. Confirm inventory restoration and a rate decrease on a controlled unlocked fixture.

### Phase 3 — Connected interface

The React interface uses the checked-in Stitch layouts for Executive Overview, Admin Control Center, Check-In & Arrival Calendar, Guest Booking Simulator, and AI Rate Explainability. Rates and availability refresh from FastAPI every five seconds and after local actions. The overview, rate controls, Sync All, market editors, historical CSV upload and activation, explainability, guest booking, arrivals, and audit listings are connected. The calendar and Live Bookings share the same roster and check-in/cancellation transactions. Guest contact fields remain local to the confirmation, and the hotel uses tier inventory without assigning physical room keys. This local demo needs authentication and authorization before public deployment.

- [ ] Build React routes from Stitch and wire all controls to FastAPI.
- [x] Test guest and admin tabs side by side. Verify updates without manual refresh.
- [ ] Compare each screen with its reference at desktop and mobile widths.
- [x] Verify that the Overview and CSV use the same selected tier and What-If settings, reconcile projected totals, and preserve published rates.

**Gate:** Complete a multi-night booking, inspect the explanation, cancel, then check in a different arrival. Verify totals and status across both tabs.

### Phase 4 — Integration and presentation

Two runs against a disposable PostgreSQL 17 database verified the seeded reset, the ₹800 Deluxe extra-guest fee, cancellation inventory restoration, and last-room contention. The second connection waited for the first transaction, then received a sold-out conflict. A rejected multi-night booking left the other nights untouched, and retrying the winning request returned the original booking.

Two FastAPI runs using the trained model and the disposable PostgreSQL database published the Standard Flash Rush fixture from ₹2,800 to ₹3,006 and restored ₹2,800 through Undo. The live Supabase Realtime client rejoined after a forced socket close. The production preview now permits the configured HTTPS and WebSocket origins, and all five routes served from a clean checkout alongside the offline forecast API.

Two browser tabs on the isolated database confirmed that a two-night Deluxe booking for three guests appeared in Admin, and Admin cancellation restored Guest availability from 15 to 16 without a manual reload. The browser run used polling. All five layouts fit at 1440 and 390 pixels after the Overview action row was allowed to wrap, keeping Export CSV visible on mobile.

An empty Broadcast sent directly on the live Supabase refresh channel reached both browser tabs in the isolated demo. A separate hosted test verified the database trigger itself. A committed Standard booking through the live Supabase booking routine triggered both browser requests in 271 ms. Admin showed Confirmed and Guest availability went from 20 to 19. Cancellation triggered Admin in 260 ms and Guest in 259 ms. Admin showed Cancelled and Guest availability returned to 20. A database read confirmed both synthetic trials were cancelled, availability was restored and the live rate stayed at ₹2,800. The browser harness supplied the test booking and availability from the connector because the local FastAPI process had no service-role credentials.

With the local FastAPI process connected to hosted Supabase, a Guest tab created a one-night Standard booking through the normal quote and booking routes. Admin refetched its roster 269 ms after the live notification and showed Confirmed. Guest availability went from 20 to 19. The Admin tab cancelled through FastAPI, then the Guest tab refetched availability 256 ms after the notification and showed 20 rooms again. An independent hosted database read confirmed Cancelled status, the unchanged ₹2,800 rate, and one audit entry each for booking and cancellation. Both tabs used the normal FastAPI endpoints throughout this run.

The reset migration had dropped market inputs from the pricing snapshot. Migration `20261231072248_restore_market_pricing_snapshot.sql` restores event boosts and competitor medians and retains the active-booking filter for pickup. A hosted read verified both market fields are present in all 120 rows and anonymous execution is denied. In the isolated weak-pace walkthrough, a 40% event boost produced a ₹26 downward damping adjustment, the drawer showed Conflict Override, and the Standard recommendation held at its ₹1,950 floor. The isolated check-in walkthrough confirmed that Calendar and Admin both show Checked In, future arrivals are rejected, and retries retain a single audit entry.

- [x] Test cold start from a clean checkout using the README setup.
- [ ] Verify reset restores the seeded demo in under two seconds on the demo environment. Verify the rush changes the published rate in the prepared Auto-Pilot fixture and produces a toast, audit entry and visible velocity contribution. Test Undo conflicts, malformed CSV, failed training and reconnect.
- [x] Deliver source, migrations, sample CSV, model reproduction steps, test results and a README with formulas and demo script.

The clean checkout passed all 27 backend tests and 10 frontend tests, built successfully, served an offline forecast and sample CSV, and reproduced a 120-row forecast from new model artifacts. The timed browser runs used the clean build and a disposable PostgreSQL instance behind FastAPI with a local database adapter. Each run began from the same seeded state and used fallback polling. Setup and narration were excluded.

| Stage | Run 1 | Run 2 |
|---|---:|---:|
| Executive Overview | 0.6 s | 0.4 s |
| Auto-Pilot Flash Rush and velocity drawer | 9.3 s | 10.0 s |
| Deluxe booking, fee, cancellation and inventory recovery | 13.6 s | 13.1 s |
| Weak-pace event and rate floor | 0.3 s | 0.5 s |
| **Total measured time** | **23.9 s** | **23.9 s** |

The failed-training integration test activates a real candidate and injects an error at XGBoost's fit step on the next upload. FastAPI returns 500, the active pointer and model files stay byte-for-byte identical, and all 120 forecast rows remain unchanged. A subsequent upload trains a new candidate while the original model stays active. All 21 backend integration tests passed. Hosted reset timing remains pending.

Export CSV uses the same tier and What-If parameters as Executive Overview, with shared nightly projection calculations. An isolated fixture verified contracted revenue and rate bounds. A browser download backed by live Supabase selected Deluxe with −20% competitor change and +40% event boost. All 30 exported rows matched the selection, and static, dynamic, and scenario revenue, uplift, and scenario RevPAR reconciled with the Overview. This was a read-only check.

The supplied V2 audit and patch bundle were reconciled with the current Supabase design. The smooth velocity rule replaces the previous binary two-booking adjustment. A same-date tier ladder adjusts recommendations before publication. Live publication retains the per-row locks, bounds and step cap, so a lock or capped step can delay alignment across published tiers. The Guest calendar and optional MCP tools read and write via the existing FastAPI backend. The calendar uses published rates, excludes sold-out and missing nights from ranges, and feeds the existing quote and fee calculation. The separate in-memory booking store and its operator shock endpoint remain outside the connected demo. Audit Monte Carlo figures are illustrative and were not used as measured results. Hosted reset timing remains pending.

The five Stitch references were rendered alongside the app at 390 px and 1440 px. Follow-up browser checks confirmed the drawer fits within both viewports, all five routes render without page-level horizontal overflow, and selecting the calendar's three-night window preserves the existing extra-guest fee. The available local photos follow room selection. The V2 archive contained no replacement gallery assets, and an original remote gallery URL returned HTML. All 37 backend tests, 11 frontend tests, and the production build passed. MCP request forwarding was tested with a stub at the HTTP boundary. The optional protocol runtime could not be installed in the verification environment.

The Monte Carlo evaluation uses 10,000 paired trials per scenario and seed 2027. The checked-in report reproduced byte for byte from the synthetic 120-row forecast. The reference scenario increased mean net revenue by ₹87,098 and reduced mean estimated operating profit by ₹1,194. The conservative and strong-demand scenarios produced profit changes of −₹1,34,021 and +₹1,44,997 respectively. The README and machine-readable report document the cost assumptions and uncertainty. The two simulation invariant tests and all 39 backend tests, 11 frontend tests and the production build passed.

The [public Vercel demo](https://tirupati-revenue-demo.vercel.app/) uses a read-only synthetic snapshot. Vercel MCP reported Ready. All five public routes returned successfully, the exported Deluxe scenario matched its Overview totals, and a booking POST returned 405. Live Supabase operations remain on the connected loopback app. GitHub auto-deployment is pending a Vercel GitHub login connection. Hosted reset timing remains pending.

**Gate:** Run the walkthrough twice from the same seed. Record any unverified checks and known limitations. Do not claim production readiness or measured business gains from simulations.

## 9. One-minute interview walkthrough

| Time | Action |
|---|---|
| 0–10 seconds | Open the overview. Identify the 30-day horizon, IST date and projected RevPAR difference versus fixed pricing. |
| 10–30 seconds | In Auto-Pilot, select the prepared rush fixture. Simulate bookings and open the drawer. Show the velocity contribution and publication cap. |
| 30–50 seconds | Book Deluxe for three guests. Point out the flat fee. Return to admin, cancel the booking and show inventory returning and the recalculated recommendation. |
| 50–60 seconds | Open the weak-pace event fixture. Explain how damping reduces event pressure and the floor protects the minimum rate. |

## 10. Acceptance fixtures

| Case | Expected result |
|---|---|
| 18:29 UTC followed by 18:30 UTC | IST advances to the next business day exactly once |
| 20 Standard bookings at 8% cancellation estimate | 92% effective occupancy, zero physical availability, Deluxe spillover |
| 15% effective occupancy and three bookings/hour versus one normal | Rush contributes positive pressure despite low occupancy |
| Event uplift with pace gap −0.25 | Retain one quarter of positive event pressure |
| Automatic ₹4,200 → ₹5,050 request | Publish at most ₹4,830 without manual approval |
| ₹4,200 → ₹4,235 suggestion | Hold ₹4,200 unless a hard bound requires correction |
| Locked rate and bulk sync | Live rate unchanged, suggestion visible, skipped count incremented |
| One sold-out night in a three-night stay | Reject the whole stay with no partial inventory change |
| Invalid CSV or failed retraining | Active model and current published rates unchanged |
| Scenario preview in a second tab | Guest quote and persisted state unchanged |
