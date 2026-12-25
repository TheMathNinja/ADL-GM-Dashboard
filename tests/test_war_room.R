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

# Check partial, entire and repeated overnight pauses, plus a commissioner
# replacement which followed a later selection.
epoch <- function(t) as.numeric(as.POSIXct(t, tz = "America/New_York"))
timed <- function(when, code, slot = "1.01") list(owner=code, time=epoch(when), player="1", slot=slot)
suspension <- list(draftTimerSusp = "01 08")
sample <- list(timed("2026-04-28 08:00:48","SEA"), timed("2026-04-29 01:00:00","DAL"),
               timed("2026-04-29 05:00:00","SEA"), timed("2026-04-29 08:30:00","NYG"),
               timed("2026-05-01 08:30:00","DAL"))
wait <- war_waits(list(NFC=sample), suspension)$NFC
stopifnot(wait$SEA$total == 48, wait$SEA$average == 24, wait$NYG$total == 1800,
          wait$DAL$total == 51 * 3600 - 48, wait$DAL$picks == 2L)
amended <- list(timed("2026-05-01 19:02:39","NEP"),
    c(timed("2026-05-02 07:33:38","BUF","4.08"),list(timeoutCorrection=TRUE)),
    timed("2026-05-02 06:26:14","IND","4.09"))
fixed <- war_waits(list(AFC=amended), suspension)$AFC
stopifnot(fixed$BUF$total == 4*3600, fixed$IND$total == 3600 + 57*60 + 21)
for (conf in war_conferences) {
  actual <- war_waits(snapshot$results, suspension)[[conf]]
  stopifnot(sum(vapply(actual, "[[", 0L, "picks")) == 96L,
            isTRUE(all.equal(actual, snapshot$waits[[conf]], tolerance = 1e-6)))
}

# Both DP indices start at zero. FP rounds are one-based. Reverse gave-up
# lists to describe what each team receives, without publishing comments.
trade <- list(type="TRADE", timestamp="500", franchise="0001", franchise2="0002",
              franchise1_gave_up="DP_0_0,DP_3_18,", franchise2_gave_up="99,FP_0005_2027_1,",
              comments="private note")
log <- list(transaction=list(trade, modifyList(trade,list(timestamp="650",franchise2_gave_up="")),
    modifyList(trade,list(franchise1_gave_up="99,",franchise2_gave_up="100,")),
    modifyList(trade,list(type="PROPOSAL"))))
deals <- war_trades(log, snapshot$teams, 2026, c("99"="Test Veteran"))
stopifnot(length(deals$NFC)==2L, !length(deals$AFC), deals$NFC[[1]]$time==650,
    !length(deals$NFC[[1]]$sides[[1]]$receives), !grepl("private note",jsonlite::toJSON(deals)))
sides <- deals$NFC[[2]]$sides
stopifnot(sides[[1]]$team=="DAL", sides[[1]]$receives[[1]]$player=="Test Veteran",
          sides[[1]]$receives[[2]]$from=="CHI", sides[[1]]$receives[[2]]$round==1,
          sides[[2]]$team=="NYG", sides[[2]]$receives[[1]]$slot=="1.01",
          sides[[2]]$receives[[2]]$slot=="4.19")
stopifnot(inherits(try(war_trades(list(transaction=list(modifyList(trade,list(franchise2="0017")))),
    snapshot$teams,2026,NULL), silent=TRUE),"try-error"))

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
fresh <- suppressMessages(war_refresh(year, NULL, cache, fetch, now = 100000))
stopifnot(identical(fresh$waits, war_waits(result, NULL)), identical(fresh$trades,snapshot$trades))
stopifnot(length(calls) == 4, identical(fresh$results, result),
  identical(fresh$future, snapshot$future), identical(fresh$players, snapshot$players),
  setequal(unlist(fresh$errors), c("teams", "players", "future", "trades")))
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
