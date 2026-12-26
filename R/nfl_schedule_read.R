# nflreadr may warn on a failed download and return a columnless table.
# Retry the read alone, before any transformation or cache write.
read_regular_schedule <- function(season, fetch = nflreadr::load_schedules, sleep = Sys.sleep) {
  delays <- c(10, 30)
  required <- c("season", "game_type", "week", "gameday", "gametime", "away_team", "home_team")
  transient <- function(cnd) {
    grepl("HTTP (status was ['\"]?)?(408|500|502|503|504)\\b|timed out|timeout was reached",
          conditionMessage(cnd), ignore.case = TRUE)
  }
  for (attempt in seq_len(length(delays) + 1L)) {
    unavailable <- FALSE
    games <- tryCatch(withCallingHandlers(
      fetch(seasons = season),
      warning = function(w) {
        if (transient(w)) unavailable <<- TRUE
      }
    ), error = identity)
    if (inherits(games, "error")) {
      if (!unavailable && !transient(games)) stop(games)
      unavailable <- TRUE
    }
    if (!unavailable) {
      if (!is.data.frame(games) || !all(required %in% names(games))) {
        stop("NFL schedule is missing required columns")
      }
      keep <- games[["season"]] == season & games[["game_type"]] == "REG"
      if (!any(keep, na.rm = TRUE)) stop("No regular season schedule for ", season)
      return(games[which(keep), , drop = FALSE])
    }
    if (attempt > length(delays)) stop("NFL schedule download failed after three attempts")
    message("Temporary NFL schedule download failure. Retrying in ", delays[attempt], " seconds.")
    sleep(delays[attempt])
  }
}
