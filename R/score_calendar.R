# Read the same verified Thursday dates used by the MFL poller.
score_thursdays <- function(season, directory = "data") {
  path <- file.path(directory, sprintf("score_thursdays_%d.txt", season))
  if (!file.exists(path) && season == 2026L) {
    return(as.Date("2026-09-17") + 7L * 0:16)
  }
  if (!file.exists(path)) stop("Missing verified MFL calendar for ", season)
  dates <- as.Date(readLines(path, warn = FALSE), format = "%Y-%m-%d")
  if (length(dates) != 17L || anyNA(dates) || any(diff(dates) <= 0) ||
      any(as.POSIXlt(dates)$wday != 4L) ||
      any(dates < as.Date(sprintf("%d-08-01", season))) ||
      any(dates >= as.Date(sprintf("%d-02-01", season + 1L)))) {
    stop("Invalid MFL calendar for ", season)
  }
  dates
}

completed_score_week <- function(today, season) {
  sum(as.Date(today) >= score_thursdays(season) - 2L)
}
