#!/usr/bin/env Rscript

# Build the single validated ADL team-week snapshot and the comparison-only
# Elo result. This stage contains no EXT, playoff, or Bonus Games publishing.
source("scripts/get_adl_playoff_picture.R")
source("R/weekly_system.R")

metadata <- read.csv("data/score_metadata.csv", stringsAsFactors = FALSE)
if (nrow(metadata) != 1L || !all(c("season", "week", "status", "refreshed_at") %in% names(metadata))) {
  stop("Missing or invalid score metadata.")
}
season <- as.integer(metadata$season[[1]])
through_week <- as.integer(metadata$week[[1]])
if (!is.finite(season) || !is.finite(through_week) || through_week < 1L || through_week > 17L) {
  stop("Invalid season or completed week in score metadata.")
}

if (season >= 2026L) {
  options(adl.shared_starters = list(season = season, path = metadata$starters_path[[1]]))
}
team_weeks <- build_adl_team_week_data(season, through_week)
if (season >= 2026L) {
  pool <- adl_fetch("starters", adl_connection(season), week = seq_len(through_week))
  reported <- pool |>
    dplyr::group_by(week, franchise_id) |>
    dplyr::summarise(mfl_selected = sum(player_score[mfl_should_start == 1], na.rm = TRUE),
                     .groups = "drop")
  audit <- team_weeks |>
    dplyr::select(season, week, franchise_id, franchise_name, potential_points) |>
    dplyr::left_join(reported, by = c("week", "franchise_id")) |>
    dplyr::mutate(correction = round(potential_points - mfl_selected, 6))
  if (anyNA(audit$mfl_selected)) stop("Incomplete ADL potential audit")
  readr::write_csv(audit, "data/adl_potential_audit.csv")
}
shadow <- calculate_adl_elo(team_weeks, season)
if (nrow(shadow) != 32L * (through_week + 1L) || any(!is.finite(shadow$elo))) {
  stop("Internal Elo comparison output is incomplete.")
}

readr::write_csv(team_weeks, "data/weekly_team_metrics.csv", na = "")
readr::write_csv(shadow, "data/elo_shadow_ratings.csv", na = "")
readr::write_csv(
  data.frame(
    season = season,
    through_week = through_week,
    status = metadata$status[[1]],
    source_rows = nrow(team_weeks),
    source_refreshed_at = metadata$refreshed_at[[1]],
    validated_at = format(Sys.time(), tz = "UTC", usetz = TRUE)
  ),
  "data/weekly_source_metadata.csv",
  na = ""
)

message("Validated one ADL MFL snapshot through Week ", through_week, ".")

snapshot_path <- adl_snapshot_path()
if (!is.null(snapshot_path)) saveRDS(list(metadata=metadata, teams=team_weeks), snapshot_path)
