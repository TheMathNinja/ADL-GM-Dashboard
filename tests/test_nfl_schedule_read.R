source("R/nfl_schedule_read.R")

games <- data.frame(season = c(2025L, 2026L, 2026L), game_type = c("REG", "REG", "POST"),
                    gameday = "2026-09-13", gametime = "13:00", week = 1L,
                    away_team = "CHI", home_team = "DET")
outage <- "cannot open URL: HTTP status was '503 Service Unavailable'"
exercise <- function(results) {
  calls <- 0L
  delays <- numeric()
  value <- tryCatch(suppressWarnings(read_regular_schedule(2026L, function(seasons) {
    stopifnot(identical(seasons, 2026L))
    calls <<- calls + 1L
    result <- results[[calls]]
    if (inherits(result, "error")) stop(result)
    if (identical(result, "outage")) {
      warning(outage)
      warning("Failed to readRDS from schedule feed")
      return(data.frame(roof = character()))
    }
    result
  }, function(seconds) delays <<- c(delays, seconds))), error = identity)
  list(value = value, calls = calls, delays = delays)
}

ok <- exercise(list(games))
stopifnot(identical(ok$value, games[2, ]), !length(ok$delays))
retry <- exercise(list("outage", simpleError(outage), games))
stopifnot(identical(retry$value, ok$value), identical(retry$delays, c(10, 30)))
failed <- exercise(rep(list("outage"), 3))
stopifnot(failed$calls == 3L, inherits(failed$value, "error"),
          identical(failed$delays, c(10, 30)))
for (bad in list(simpleError("HTTP status was '403 Forbidden'"), games[0, ],
                 games[-2, ], games[, -1], games[, -4])) {
  rejected <- exercise(list(bad, games))
  stopifnot(inherits(rejected$value, "error"), rejected$calls == 1L, !length(rejected$delays))
}
message("NFL schedule retry and season selection passed")
