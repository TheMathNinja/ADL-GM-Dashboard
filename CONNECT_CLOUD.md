> Retired. Do not follow the historical migration steps below. See README.md for GitHub Pages publication. No hosted Shiny deployment is required.

# EXT calculator migration

Scope is analyticsff/adl-ext-calculator (17375209) only. Keep the original
archived app after finalization so its redirect continues to work.

1. Verify the account email, link shinyapps.io in Connect Cloud, and confirm
   support for R publishing by client credentials and content secrets.
   Check the latest score and roster metadata and the deployment queue.
2. The default ADL_DEPLOY_TARGET is shinyapps. Before copying the app, set
   the repository variable to stage and run deploy_dashboard.yml. Verify
   success before choosing Migrate. Stage omits the dispatch token. During
   staging, the in-app shared refresh request is unavailable. Scheduled
   updates remain enabled. If migration stalls, restore shinyapps and
   redeploy, then repeat staging before copying.
3. In Preview, confirm the account and EXT content ID from the admin URL.
   Set repository variables POSIT_ACCOUNT and POSIT_EXT_CONTENT_ID.
   Store POSIT_CLIENT_ID and POSIT_CLIENT_SECRET only in GitHub Actions
   secrets. Use the minimum permissions needed to publish. Verify that
   the manual refresh token is scoped to the intended repository.
4. Set ADL_DEPLOY_TARGET to preview and deploy. Validate both hosts against
   the same snapshot. Check salary inputs, ranks, smoothing, both conferences,
   deep links, mobile, cap manager, picks, and manual and scheduled refreshes.
   Confirm Cloud content secrets work and the preview URL remains unchanged.
   Check a complete scoring cycle including preliminary and official ranks.
5. Before finalization, failures can be handled by returning the variable to
   shinyapps and redeploying. Finalization is irreversible. During a quiet
   period with no pending deploys, set cloud, deploy to the existing ID,
   verify the new version, then finalize and check old links and query strings.
   After finalization, recover by deploying a known good version to that same ID.
