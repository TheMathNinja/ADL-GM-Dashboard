Sys.setenv(ADL_GM_FORCE_LIVE_ROSTERS = "TRUE")

source("scripts/prepare_ext_data.R", local = new.env(parent = globalenv()))
cap_refreshed <- tryCatch({
  source("scripts/prepare_cap_manager.R", local = new.env(parent = globalenv()))
  TRUE
}, cap_roster_salary_pending = function(error) {
  season <- as.integer(Sys.getenv("CURRENT_SEASON", unset=format(Sys.Date(), "%Y")))
  previous <- jsonlite::fromJSON("data/cap_manager.json")
  if (!identical(as.integer(previous$season), season) || !is.data.frame(previous$roster) ||
      !nrow(previous$roster) || any(!is.finite(previous$roster$prev_salary)) ||
      !is.character(previous$refreshed_at) || length(previous$refreshed_at) != 1L) stop(error)
  message(conditionMessage(error), ". Retained the verified Salary Cap Manager snapshot from ",
          previous$refreshed_at, " UTC. No salary was inferred or updated.")
  summary_path <- Sys.getenv("GITHUB_STEP_SUMMARY")
  if (nzchar(summary_path)) cat("Salary Cap Manager: retained prior snapshot pending MFL salary correction.\n",
                                file=summary_path, append=TRUE)
  FALSE
})
message(if (cap_refreshed) "Refreshed live rosters and rebuilt EXT and Salary Cap Manager data." else
  "Refreshed live rosters and EXT; Salary Cap Manager was not refreshed.")
