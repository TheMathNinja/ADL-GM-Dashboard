# Rebuild the public, sanitized fallback from the current ADL season.
source("R/ext_engine.R")
source("R/nfl_teams.R")
source("R/war_room.R")
season <- read.csv("data/score_metadata.csv", nrows = 1)$season[[1]]
branding <- read.csv("data/ext_candidates.csv")
teams <- war_teams(war_mfl("league", season), branding)
results <- war_results(war_mfl("draftResults", season), teams)
waits <- list()
for (unit in names(war_conferences)) {
  conf <- war_conferences[[unit]]
  made <- Filter(function(p) nzchar(p$player), results[[conf]])
  if (length(made)) waits[[conf]] <- war_wait_rows(war_wait_report(season, unit), teams, conf, made)
}
players <- war_players(war_mfl("players", season), season)
# MFL excludes positions such as offensive linemen, so use the complete NFL draft.
nfl <- nflreadr::load_draft_picks(season)
round_starts <- vapply(1:7, function(round) min(nfl$pick[nfl$round == round]), numeric(1))
stopifnot(all(is.finite(round_starts)), round_starts[1] == 1, all(diff(round_starts) > 0))
rights <- war_rights(war_mfl("futureDraftPicks", season), teams, season)
future <- war_projections(rights, teams, season)
stopifnot(length(players) > 0L)
now <- as.numeric(Sys.time())
jsonlite::write_json(list(season = season, nflRoundStarts = round_starts, teams = teams, results = results, waits = waits, players = players,
  future = future, rights = rights, updated = list(teams = now, results = now, players = now, future = now)),
  "docs/war-room/snapshot.json", auto_unbox = TRUE, na = "null")
