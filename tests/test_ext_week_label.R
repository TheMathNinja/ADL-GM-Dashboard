source("R/score_calendar.R")
definitions <- parse(file = "app.R")
week_fn <- Filter(function(x) is.call(x) && identical(x[[1L]], as.name("<-")) &&
  identical(x[[2L]], as.name("active_nfl_week")), as.list(definitions))
stopifnot(length(week_fn) == 1L)
eval(week_fn[[1L]])
week <- function(day) active_nfl_week(as.POSIXct(day, tz = "UTC"), 2026L)
stopifnot(week("2026-09-08 03:59:59") == 0L, week("2026-09-08 04:00:00") == 1L,
          week("2026-12-15 04:59:59") == 14L, week("2026-12-15 05:00:00") == 15L,
          week("2027-01-12 12:00:00") == 18L)
