# Run immediately after cache_current_scores.R in the shared score workflow.
source("scripts/get_adl_playoff_picture.R")

refresh_playoff_from_score_cache <- function(
    metadata_path = "data/score_metadata.csv",
    out_dir = file.path("docs", "playoff-picture"),
    cache_dir = file.path("cache", "playoff-picture"),
    n_sims = 12000L) {
  metadata <- read.csv(metadata_path, stringsAsFactors = FALSE)
  required <- c("season", "week", "starters_path", "refreshed_at", "status")
  if (nrow(metadata) != 1L || !all(required %in% names(metadata))) stop("Missing score-run metadata.")
  season <- as.integer(metadata$season)
  expected_season <- as.integer(Sys.getenv("CURRENT_SEASON", "2026"))
  if (is.na(season) || season != expected_season || is.na(metadata$week) || metadata$week < 1L) {
    stop("Score-run metadata has the wrong season or no completed week.")
  }
  if (!file.exists(metadata$starters_path)) stop("The score job's starter cache is missing.")
  week <- min(as.integer(metadata$week), 17L)
  build_playoff_swing <- Sys.getenv("REFRESH_PROCESS", "preliminary") != "corrections"
  source("R/weekly_system.R", local=TRUE)
  snapshot_path <- adl_snapshot_path()
  validated <- if (!is.null(snapshot_path)) adl_read_validated_teams(snapshot_path, metadata)
  prepare_lineup_status(metadata)
  old_options <- options(adl.validated_teams = validated, adl.shared_starters = list(season = season, path = metadata$starters_path),
                         adl.output_dir = out_dir, adl.n_sims = n_sims, adl.completed_week = week,
                         adl.score_status = metadata$status,
                         adl.build_playoff_swing = build_playoff_swing)
  on.exit(options(old_options), add = TRUE)
  snapshot <- run_adl_playoff_picture(season, week, out_dir = out_dir, cache_dir = cache_dir,
                                     rebuild_archive = FALSE, n_sims = n_sims)
  swing <- attr(snapshot, "playoff_swing")
  runtime <- attr(snapshot, "simulation_runtime")
  if (is.null(swing)) swing <- tibble::tibble()
  if (is.null(runtime)) runtime <- list(simulation_seconds = NA_real_, playoff_swing_seconds = NA_real_)
  if (build_playoff_swing) {
    if (week %in% 12:16) {
      source("scripts/postseason_gotw_points.R", local=TRUE)
      regular <- ADL_weekly_history[ADL_weekly_history$season == season &
                                   ADL_weekly_history$week == 12L, ]
      write_adl_postseason_gotw_points(regular, ADL_weekly_history, season, week)
    }
    readr::write_csv(swing, file.path("data", "playoff_swing.csv"), na = "")
    readr::write_csv(
      tibble::tibble(
        season = season, through_week = week, simulations = n_sims,
        simulation_seconds = runtime$simulation_seconds,
        playoff_swing_seconds = runtime$playoff_swing_seconds,
        matchup_count = nrow(swing)
      ),
      file.path("data", "playoff_swing_runtime.csv"), na = ""
    )
  } else {
    message("Correction refresh: preserving Tuesday Game of the Week swing data.")
  }
  source("R/weekly_system.R")
  weekly_outputs <- write_weekly_system_outputs(snapshot, season, week)
  # Historical outlooks are immutable during normal weekly publication. A
  # deliberate maintenance run may opt in when a template migration requires it.
  rerender_history <- tolower(Sys.getenv("ADL_RERENDER_PLAYOFF_HISTORY", "false")) %in%
    c("1", "true", "yes")
  if (rerender_history && week > 1L) {
    for (prior in seq_len(week - 1L)) {
      options(adl.completed_week = prior)
      previous <- get_adl_playoff_picture(season, min(prior, adl_max_week))
      write_adl_week_html(previous, season, prior, through_week = week, repo_dir = out_dir)
    }
  } else {
    message("Preserving previously published playoff outlook archives.")
  }
  options(adl.completed_week = week)
  readr::write_csv(data.frame(season = season, through_week = week, score_status = metadata$status,
                            scores_refreshed_at = metadata$refreshed_at,
                            report_refreshed_at = format(Sys.time(), tz = "UTC", usetz = TRUE),
                            simulations = n_sims,
                            scoring_level_method = "observed_ytd_league_ppg",
                            scoring_estimation_method = "coherent_ppg_normalized_eb_nig",
                            scoring_estimation_version = "adl-availability-constrained-35-0-55-10-lognormal-linear-v10",
                            mean_training_years = "2021-2025",
                            innovation_training_years = "2018-2025",
                            shared_scoring_trajectories = TRUE,
                            observed_league_ppg = mean(snapshot[["Points For"]] / week),
                            forecast_league_ppg = if (week < adl_max_week)
                              mean((snapshot$pred_points_for - snapshot[["Points For"]]) / (adl_max_week - week)) else NA_real_),
                    file.path("data", "playoff_picture_metadata.csv"))
  message(
    "Unified weekly system refreshed from ", metadata$status, " scores through Week ", week,
    ": Extension Calculator, Elo, Bonus Games, and playoff forecast are aligned."
  )
  invisible(list(snapshot = snapshot, weekly = weekly_outputs))
}

if (sys.nframe() == 0L) refresh_playoff_from_score_cache()


