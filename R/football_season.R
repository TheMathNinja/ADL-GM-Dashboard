# Match scripts/football_season.py for standalone jobs.
football_season <- function(now = Sys.time()) {
  override <- Sys.getenv("CURRENT_SEASON", unset = "")
  if (nzchar(override)) {
    stopifnot(grepl("^[0-9]{4}$", override))
    return(as.integer(override))
  }
  local <- as.POSIXlt(now, tz = "America/New_York")
  local$year + 1900L - (local$mon == 0L)
}
