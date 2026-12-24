source("R/ext_engine.R")
source("R/nfl_teams.R")
source("R/war_room.R")
snapshot <- jsonlite::read_json("docs/war-room/snapshot.json")
for (conf in war_conferences) {
  for (board in list(snapshot$results[[conf]], snapshot$future[[conf]])) {
    slots <- vapply(board, "[[", "", "slot")
    stopifnot(length(slots) == 96L, !anyDuplicated(slots), !is.unsorted(slots))
  }
}
# Out-of-order units, multi-hop ownership, a skip and an upcoming pick.
pick <- function(n, owner, player = "", time = "0", comments = "")
  list(round = "01", pick = as.character(n), franchise = owner, player = player,
    timestamp = time, comments = comments)
raw <- list(draftUnit = list(
  list(unit = "CONFERENCE01", draftPick = list(pick(1, "0017", "0000", "123"))),
  list(unit = "CONFERENCE00", draftPick = list(pick(2, "0002", "0000"),
    pick(1, "0005", "17462", "456",
      "[Pick traded from Dallas Cowboys.\nPick traded from New York Giants.] private note")))))
result <- war_results(raw, snapshot$teams)
stopifnot(result$NFC[[1]]$slot == "1.01", result$NFC[[1]]$owner == "CHI",
  result$NFC[[1]]$origin == "via DAL", result$NFC[[2]]$player == "",
  result$AFC[[1]]$player == "0000", !grepl("private note", jsonlite::toJSON(result)))
bad <- raw
bad$draftUnit[[2]]$draftPick[[2]]$pick <- "2"
stopifnot(inherits(try(war_results(bad, snapshot$teams), silent = TRUE), "try-error"))

# Build an untraded class, then move one original pick without moving the others.
year <- snapshot$season
future <- list(franchise = lapply(names(snapshot$teams), function(id)
  list(id = id, futureDraftPick = lapply(1:5, function(round)
    list(year = year + 1, round = round, originalPickFor = id)))))
future$franchise[[2]]$futureDraftPick[[6]] <- future$franchise[[1]]$futureDraftPick[[1]]
future$franchise[[1]]$futureDraftPick <- future$franchise[[1]]$futureDraftPick[-1]
projection <- war_projections(future, snapshot$teams, year)
via <- Filter(function(p) p$origin == "via DAL", projection$NFC)
stopifnot(length(via) == 1, via[[1]]$owner == "NYG", startsWith(via[[1]]$slot, "1."),
  all(lengths(projection) == 96L))
for (conf in war_conferences) {
  extra <- Filter(function(p) as.integer(substr(p$slot, 3, 4)) > 16, projection[[conf]])
  stopifnot(identical(vapply(extra, "[[", "", "slot"),
                      readRDS("data/comp_picks.rds")$conferences[[conf]]$display$Pick))
  stopifnot(length(extra) == 16, all(vapply(extra, "[[", TRUE, "projected")))
}

cache <- new.env()
calls <- character()
fetch <- function(endpoint, season) {
  calls <<- c(calls, endpoint)
  if (endpoint == "draftResults") return(raw)
  stop("simulated outage")
}
saved <- war_refresh(year, NULL, cache, fetch, saved_only = TRUE)
stopifnot(!length(calls), saved$loading)
fresh <- suppressMessages(war_refresh(year, NULL, cache, fetch, now = 100000))
stopifnot(length(calls) == 4, identical(fresh$results, result),
  identical(fresh$future, snapshot$future), identical(fresh$players, snapshot$players),
  setequal(unlist(fresh$errors), c("teams", "players", "future")))
invisible(war_refresh(year, NULL, cache, fetch, now = 100005))
stopifnot(length(calls) == 4)
raw <- bad
retry <- suppressMessages(war_refresh(year, NULL, cache, fetch, now = 100030))
stopifnot(length(calls) == 8, identical(retry$results, result), "results" %in% retry$errors,
          retry$updated$results == 100000)
# Check that the Pages response uses a JSON body, includes no private notes and
# can be read by the ADL dashboard without a Shiny browser session.
war_cache <- cache
war_cache$checked <- lapply(cache$checked, function(x) as.numeric(Sys.time()))
resp <- war_room_response(year, NULL)
stopifnot(resp$status == 200L, startsWith(resp$content_type, "application/json"),
          resp$headers[["Access-Control-Allow-Origin"]] == "https://themathninja.github.io",
          jsonlite::fromJSON(resp$content, simplifyVector = FALSE)$results$NFC[[1]]$origin == "via DAL",
          !grepl("private note", resp$content))
message("PASS: ADL draft origins, projected awards, conference isolation, cache recovery and public feed.")
