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
stopifnot(war_college(list(college = "Miami (Ohio)"), 2026) == "Miami (OH)",
          war_college(list(college = "Miami (Fla.)"), 2026) == "Miami (FL)",
          war_college(list(id = "17753"), 2026) == "James Madison",
          war_college(list(id = "17753"), 2027) == "",
          war_college(list(id = "17753", college = "Indiana"), 2026) == "Indiana")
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

# Only a matching conference and pick count can supply wait times. Never
# serialize MFL owner tooltips or recompute the average from a rounded total.
wait_doc <- xml2::read_html(paste0(
  '<table><caption><span>Average Time Waiting To Make Pick</span></caption>',
  '<tr><td class="franchisename"><a title="private owner" class="franchise_0005 ">Chicago Bears</a></td>',
  '<td class="points">1 day</td><td class="points">54 minutes</td><td class="points">1</td></tr></table>'))
made <- result$NFC[1]
wait <- war_wait_rows(wait_doc, snapshot$teams, "NFC", made)
stopifnot(wait$CHI$total == 86400, wait$CHI$average == 3240, wait$CHI$picks == 1L,
          !grepl("private owner", jsonlite::toJSON(wait)),
          inherits(try(war_wait_rows(wait_doc, snapshot$teams, "AFC", made), silent = TRUE), "try-error"),
          inherits(try(war_wait_rows(wait_doc, snapshot$teams, "NFC", c(made, made)), silent = TRUE), "try-error"))
wait_calls <- character()
wait_fetch <- function(season, unit) {
  wait_calls <<- c(wait_calls, unit)
  if (unit == "CONFERENCE01") stop("simulated outage")
  wait_doc
}

# Build an untraded class, then move one original pick without moving the others.
year <- snapshot$season
future <- list(franchise = lapply(names(snapshot$teams), function(id)
  list(id = id, futureDraftPick = lapply(1:5, function(round)
    list(year = year + 1, round = round, originalPickFor = id)))))
future$franchise[[2]]$futureDraftPick[[6]] <- future$franchise[[1]]$futureDraftPick[[1]]
future$franchise[[1]]$futureDraftPick <- future$franchise[[1]]$futureDraftPick[-1]
rights <- war_rights(future, snapshot$teams, year)
projection <- war_projections(rights, snapshot$teams, year)
second <- future
for (i in seq_along(second$franchise)) {
  second$franchise[[i]]$futureDraftPick <- c(future$franchise[[i]]$futureDraftPick,
    lapply(future$franchise[[i]]$futureDraftPick, function(p) {p$year <- year + 2; p}))
}
both <- war_rights(second, snapshot$teams, year)
stopifnot(all(lengths(both) == 160L), identical(both[[1]], both[[2]]),
          sum(vapply(both[[2]], function(p) p$owner == "NYG" && p$from == "DAL", TRUE)) == 1L)
valid <- second
second$franchise[[1]]$futureDraftPick[[1]] <- NULL
stopifnot(inherits(try(war_rights(second, snapshot$teams, year), silent = TRUE), "try-error"))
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
fresh <- suppressMessages(war_refresh(year, NULL, cache, fetch, now = 100000, fetch_waits = wait_fetch))
stopifnot(identical(fresh$waits$NFC, wait), length(wait_calls) == 2)
war_update_waits(cache, result, wait_fetch, 100030)
stopifnot(length(wait_calls) == 2)
war_update_waits(cache, result, wait_fetch, 100061)
stopifnot(length(wait_calls) == 3, wait_calls[3] == "CONFERENCE01")
stopifnot(length(calls) == 4, identical(fresh$results, result),
  identical(fresh$future, snapshot$future), identical(fresh$players, snapshot$players),
  setequal(unlist(fresh$errors), c("teams", "players", "future")))
invisible(war_refresh(year, NULL, cache, fetch, now = 100005))
stopifnot(length(calls) == 4)
raw <- bad
retry <- suppressMessages(war_refresh(year, NULL, cache, fetch, now = 100030))
stopifnot(length(calls) == 8, identical(retry$results, result), "results" %in% retry$errors,
          retry$updated$results == 100000)
# Accept a full two-year feed and retain its rights after a partial response.
refresh_rights <- function(future, now) {
  fetch <- function(endpoint, season) {
    if (endpoint == "futureDraftPicks") return(future)
    stop("simulated outage")
  }
  suppressMessages(war_refresh(year, NULL, cache, fetch, now = now))
}
restored <- refresh_rights(valid, 100100)
stopifnot(identical(restored$rights, both), identical(restored$future, projection),
          !("future" %in% restored$errors))
partial <- refresh_rights(second, 100410)
stopifnot(identical(partial$rights, both), "future" %in% partial$errors)
missing <- refresh_rights(future, 100430)
stopifnot(identical(missing$rights, both), "future" %in% missing$errors)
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

# Clock anchors and quiet hours are independent of the server's local timezone.
epoch <- function(t) as.numeric(as.POSIXct(t, tz = "America/New_York"))
settings <- list(draftTimer = "ONS", draftLimitHours = "4:00", draftTimerSusp = "01 08")
start <- epoch("2026-04-30 23:30:00")
rows <- list(list(player = "17462", time = start), list(player = "", time = 0))
clock <- war_clock(rows, settings, list(last_pick_time = start))
stopifnot(clock$start == start, clock$limit == 14400, !clock$estimated,
  identical(clock$pauses[[3]], c(epoch("2026-05-01 01:00:00"), epoch("2026-05-01 08:00:00"))),
  war_clock(rows, settings, NULL)$estimated,
  war_clock(rows, settings, list(over = 1))$over,
  war_clock(rows, settings, list(paused = 1))$state == "Paused",
  war_clock(rows, settings, list(stopped = start, resumed = 0))$state == "Paused",
  war_clock(rows[2], settings, list(last_pick_time = start))$start == start,
  war_clock(rows[2], settings, list(last_pick_time = 0))$state == "Not started",
  war_clock(rows, list(draftTimer = "OFF"), NULL)$state == "No timer",
  is.numeric(jsonlite::fromJSON(resp$content)$serverTime))
message("PASS: MFL draft clock, first pick, manual pause, completion and overnight limits.")
