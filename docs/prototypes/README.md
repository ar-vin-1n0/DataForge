# Supplier workflow usability session

Open `supplier.html` directly in Chromium. Start with the Editor role and the dataset library. Repeat at 1440 × 900 and 390 × 844. Reload between participants to reset the catalogue.

Give the participant this task without naming any controls: “The supplier says the mouse should cost ₹550. Change the price and send it for approval.” Ask what price the sales app would receive now. Switch to Admin and ask the participant to review and publish the change. Repeat with Viewer and Empty workspace to inspect the read-only and first-use screens.

Record the first click, any points of hesitation, and the participant’s answer about the live price before and after approval. Use those observations to revise the prototype. No participant results have been recorded.

The production-build interaction tests are in `frontend/tests/e2e/supplier.spec.ts`. The API integration case `AuthAPITest.test_supplier_catalogue_review` creates and cleans up real 25- and 50-row catalogues, three accounts, and two published versions.
