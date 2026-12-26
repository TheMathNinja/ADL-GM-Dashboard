library(dplyr)
library(readr)
source("R/nfl_teams.R")
source("R/nfl_schedule_read.R")

season <- suppressWarnings(as.integer(Sys.getenv("CURRENT_SEASON", unset = format(Sys.Date(), "%Y"))))
if (is.na(season)) {
  season <- as.integer(format(Sys.Date(), "%Y"))
}

dir.create("data", recursive = TRUE, showWarnings = FALSE)

mfl_team_map <- setNames(mfl_team_codes(), mfl_team_codes())

format_kickoff_et <- function(kickoff) {
  if (is.na(kickoff)) return(NA_character_)
  label <- format(as.POSIXct(kickoff, tz = "America/New_York"), "%a %b %-d %-I:%M%p ET")
  label <- sub("AM ET$", "a ET", label)
  sub("PM ET$", "p ET", label)
}

# Do not memoize a failed download between attempts in this one-shot process.
options(nflreadr.cache = "off")
schedule <- read_regular_schedule(season) |>
  mutate(
    gameday = as.Date(.data$gameday),
    gametime = as.character(.data$gametime),
    kickoff_et = as.POSIXct(
      paste(.data$gameday, ifelse(is.na(.data$gametime) | !nzchar(.data$gametime), "00:00", .data$gametime)),
      tz = "America/New_York"
    )
  )

team_schedule <- bind_rows(
  schedule |>
    transmute(
      season = .data$season,
      week = .data$week,
      nfl_team = mfl_player_team(.data$away_team, strict = TRUE),
      opponent = mfl_player_team(.data$home_team, strict = TRUE),
      home_away = "away",
      kickoff_et = .data$kickoff_et
    ),
  schedule |>
    transmute(
      season = .data$season,
      week = .data$week,
      nfl_team = mfl_player_team(.data$home_team, strict = TRUE),
      opponent = mfl_player_team(.data$away_team, strict = TRUE),
      home_away = "home",
      kickoff_et = .data$kickoff_et
    )
) |>
  right_join(
    tidyr::crossing(
      season = season,
      week = 1:18,
      tibble::tibble(mfl_team = names(mfl_team_map), nfl_team = unname(mfl_team_map))
    ),
    by = c("season", "week", "nfl_team")
  ) |>
  mutate(
    kickoff_label = vapply(.data$kickoff_et, format_kickoff_et, character(1)),
    is_bye = is.na(.data$kickoff_et)
  ) |>
  arrange(.data$mfl_team, .data$week) |>
  select(
    .data$season,
    .data$week,
    .data$mfl_team,
    .data$nfl_team,
    .data$opponent,
    .data$home_away,
    .data$kickoff_et,
    .data$kickoff_label,
    .data$is_bye
  )

write_csv(team_schedule, file.path("data", paste0("nfl_schedule_", season, ".csv")), na = "")
write_csv(
  tibble(
    refreshed_at = format(Sys.time(), "%Y-%m-%d %H:%M:%S %Z"),
    season = season,
    source = "nflreadr::load_schedules()"
  ),
  file.path("data", "nfl_schedule_metadata.csv"),
  na = ""
)

message("Cached NFL schedule for ", season, " with ", nrow(team_schedule), " team-week rows.")
