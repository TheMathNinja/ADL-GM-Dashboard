# Rebuild the public, sanitized fallback from the current ADL season.
source("R/ext_engine.R")
source("R/nfl_teams.R")
source("R/war_room.R")
season <- read.csv("data/score_metadata.csv", nrows = 1)$season[[1]]
branding <- read.csv("data/ext_candidates.csv")
teams <- war_teams(war_mfl("league", season), branding)
results <- war_results(war_mfl("draftResults", season), teams)
players <- war_players(war_mfl("players", season), season)
future <- war_projections(war_mfl("futureDraftPicks", season), teams, season)
stopifnot(length(players) > 0L)
now <- as.numeric(Sys.time())
jsonlite::write_json(list(season = season, teams = teams, results = results, players = players,
  future = future, updated = list(teams = now, results = now, players = now, future = now)),
  "docs/war-room/snapshot.json", auto_unbox = TRUE, na = "null")
