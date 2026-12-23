Sys.setenv(ADL_GM_FORCE_LIVE_ROSTERS = "TRUE")

source("scripts/prepare_ext_data.R", local = new.env(parent = globalenv()))
cap_refreshed <- source("scripts/prepare_cap_manager.R", local = new.env(parent = globalenv()))$value
message(if (cap_refreshed) "Refreshed live rosters and rebuilt EXT and Salary Cap Manager data." else
  "Refreshed live rosters and EXT; Salary Cap Manager was not refreshed.")
