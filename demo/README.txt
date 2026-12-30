TIRUPATI FLAGSHIP | Local hotel revenue prototype

Extract the ZIP first. Open index.html in Edge or Chrome with the images folder alongside it. No installation or account is needed. Use one tab and demo names only. Changes are stored in browser local storage for this file. Reload after midnight IST to begin a new forecast window.

Demo
1. Compare Dynamic AI with Static rates. Inspect the occupancy bars and projected RevPAR. Select a tier and click a bar to review its pricing factors. The All chart opens Standard. Scenario sliders affect the overview chart, metrics and forecast export only.
2. Choose Pricing & bookings, select Standard and simulate a flash rush. Inspect tomorrow's rate using Why. The simulation adds up to four rooms while leaving one for sale. Clear rush to reverse it. Edit locks a rate until restored.
3. In Guest view, select Deluxe for three guests for two nights. The third guest adds a flat INR 600 per night. Confirm with a fictional name. Manage bookings shows the new entry. Cancel to release inventory or select Arrivals and the check-in date to simulate check-in. Checked-in stays cannot be cancelled.
4. Download Sample CSV, edit the daily counts, then upload it. Reset demo clears all locally saved changes including bookings and uploaded history.

Import
Use the exact sample header and tier spelling, one row per date and tier, at least 28 distinct past dates per tier. Supply YYYY-MM-DD dates, rooms_sold as an integer within inventory and event_pct from 0 to 100. Use simple unquoted comma-separated fields. The sample contains 730 days for each of the four tiers. No guest-level data is required.

How to interpret the estimates
Four ridge regressions learn occupancy from weekdays, annual sine and cosine terms, summer weekends and event strength. The simulated booking curve, events, competitor rates and rush assumptions are editable or generated locally. No live feeds are connected. Remaining demand responds exponentially to price. Assumed sensitivity falls with demand and during a simulated rush. Incremental reservations contribute 92% to expected demand, while confirmed rooms always count against capacity. Excess demand can move to higher tiers.

The optimizer compares a bounded range of nightly prices with the base rate. Existing rooms are valued at base in both projections. Only unsold inventory is repriced. RevPAR divides projected room revenue by available room nights. Extra guest fees are excluded. The estimates are scenarios under assumed demand responses, without independent validation or measured revenue gains. The rate breakdown shows formula contributions, not SHAP values.

This is a single-browser prototype. It has no shared database, access controls, payment processing or integration with real hotel systems.
