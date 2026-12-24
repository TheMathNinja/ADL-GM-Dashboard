# Public MFL exports only. Never send franchise records or draft comments to the browser.
war_conferences <- c(CONFERENCE00 = "NFC", CONFERENCE01 = "AFC")

war_mfl <- function(endpoint, season) {
  query <- list(TYPE = endpoint, L = "60206", JSON = "1")
  if (endpoint == "players") query$DETAILS <- "1"
  response <- httr::GET(sprintf("https://api.myfantasyleague.com/%d/export", season),
    query = query, httr::timeout(8), httr::user_agent("ADL GM Dashboard War Room"))
  httr::stop_for_status(response)
  data <- jsonlite::fromJSON(httr::content(response, as = "text", encoding = "UTF-8"),
    simplifyVector = FALSE)[[endpoint]]
  if (is.null(data)) stop("Missing MFL ", endpoint)
  data
}

war_teams <- function(league, branding) {
  divisions <- league$divisions$division
  conf <- setNames(vapply(divisions, function(d) war_conferences[[paste0("CONFERENCE", d$conference)]],
    character(1)), vapply(divisions, "[[", "", "id"))
  clubs <- league$franchises$franchise
  teams <- lapply(clubs, function(f) {
    code <- mfl_player_team(f$abbrev, strict = TRUE)
    color <- branding$team_color[match(code, branding$player_team)]
    list(code = code, name = f$name, conf = conf[[f$division]],
      color = if (grepl("^#[0-9a-fA-F]{6}$", color)) color else "#435974",
      logo = sprintf("https://a.espncdn.com/i/teamlogos/nfl/500/%s.png",
        tolower(mfl_team_to_provider(code, "espn"))))
  })
  names(teams) <- vapply(clubs, "[[", "", "id")
  stopifnot(length(teams) == 32L, setequal(vapply(teams, "[[", "", "code"), mfl_team_codes()))
  teams
}

war_players <- function(data, season) {
  players <- Filter(function(p) identical(p$draft_year, as.character(season)) &&
    p$position %in% c("QB","RB","WR","TE","PK","PN","DT","DE","LB","CB","S"), data$player)
  # MFL's draft_pick is the pick WITHIN the NFL round.
  lapply(players, function(p) list(id = p$id, name = sub("^([^,]+), (.*)$", "\\2 \\1", p$name),
    pos = p$position, nfl = mfl_player_team(p$draft_team %||% p$team),
    round = as.integer(p$draft_round %||% NA), pick = as.integer(p$draft_pick %||% NA)))
}

war_results <- function(data, teams) {
  units <- data$draftUnit
  names(units) <- vapply(units, "[[", "", "unit")
  by_name <- setNames(vapply(teams, "[[", "", "code"), vapply(teams, "[[", "", "name"))
  result <- list()
  for (key in names(war_conferences)) {
    conf <- war_conferences[[key]]
    picks <- units[[key]]$draftPick
    if (!length(picks)) stop("Missing ", conf, " draft order")
    rows <- lapply(picks, function(p) {
      team <- teams[[p$franchise]]
      stopifnot(identical(team$conf, conf))
      number <- as.integer(p$pick)
      round <- as.integer(p$round)
      stopifnot(round %in% 1:5, number %in% 1:32)
      # MFL lists transfers in order, starting with the original franchise.
      note <- p$comments %||% ""
      match <- regmatches(note, regexec("^\\[[^]]*?Pick traded from ([^.]+)\\.", note, perl = TRUE))[[1]]
      origin <- if (number > 16) "Comp" else "Own"
      if (length(match)) {
        from <- unname(by_name[match[2]])
        origin <- if (is.na(from)) "Traded" else paste("via", from)
      }
      id <- p$player %||% ""
      time <- as.numeric(p$timestamp %||% 0)
      if (id == "0000" && !isTRUE(time > 0) && !grepl("skipped", note, ignore.case = TRUE)) id <- ""
      list(slot = sprintf("%d.%02d", round, number), owner = team$code, origin = origin,
        player = id, time = time)
    })
    slots <- vapply(rows, "[[", "", "slot")
    stopifnot(!anyDuplicated(slots), length(rows) <= 96L)
    result[[conf]] <- rows[order(slots)]
  }
  result
}

war_order <- function(season, path = "docs/playoff-picture/index.html") {
  html <- paste(readLines(path, warn = FALSE), collapse = "")
  stopifnot(grepl(paste("ADL", season, "Playoff Picture"), html, fixed = TRUE))
  start <- regexpr("const draft=", html, fixed = TRUE)
  stopifnot(start > 0)
  payload <- substring(html, start + attr(start, "match.length"))
  jsonlite::fromJSON(strsplit(payload, ";const ", fixed = TRUE)[[1]][1], simplifyVector = FALSE)
}

war_projections <- function(future, teams, season, forecast = war_order(season),
                            comp = readRDS("data/comp_picks.rds")) {
  stopifnot(comp$award_year == season + 1)
  owners <- list()
  for (club in future$franchise) {
    for (pick in club$futureDraftPick) {
      if (as.integer(pick$year) != season + 1) next
      key <- paste(pick$originalPickFor, pick$round)
      stopifnot(is.null(owners[[key]]))
      owners[[key]] <- teams[[club$id]]$code
    }
  }
  if (!length(owners)) stop("No future ownership records")
  out <- list()
  for (conf in war_conferences) {
    sequence <- forecast[[conf]]
    ranks <- vapply(sequence, function(p) as.integer(p$postseason$currentPick %||% p$pick), 0L)
    stopifnot(identical(sort(ranks), 1:16))
    sequence <- sequence[order(ranks)]
    awards <- comp$conferences[[conf]]$display
    filler <- 0L
    rows <- list()
    for (round in 1:5) {
      for (n in seq_along(sequence)) {
        p <- sequence[[n]]
        from <- teams[[p$franchise_id]]$code
        owner <- owners[[paste(p$franchise_id, round)]] %||% "Pending"
        rows[[length(rows)+1L]] <- list(slot = sprintf("%d.%02d", round, n),
          owner = owner, origin = if (from == owner) "Own" else paste("via", from),
          projected = !isTRUE(p$postseason$final))
      }
      for (i in which(startsWith(awards$Pick, paste0(round, ".")))) {
        award <- awards[i, ]
        if (startsWith(award$Team, "Draft Order")) {
          filler <- filler + 1L
          team <- teams[[sequence[[filler]]$franchise_id]]
          origin <- "Draft-order filler"
        } else {
          team <- teams[[match(award$Team, vapply(teams, "[[", "", "name"))]]
          origin <- if (startsWith(award$Player, "BONUS")) "Bonus · net salary lost" else
            paste("Comp ·", award$Player)
        }
        rows[[length(rows)+1L]] <- list(slot = award$Pick,
          owner = team$code, origin = origin, projected = TRUE)
      }
    }
    stopifnot(length(rows) == 96L)
    out[[conf]] <- rows
  }
  out
}

# Share upstream reads across sessions. A failure on one feed must not freeze the others.
war_cache <- new.env(parent = emptyenv())
war_refresh <- function(season, branding, cache = war_cache, fetch = war_mfl,
                        now = as.numeric(Sys.time()), manual = FALSE, saved_only = FALSE) {
  if (!identical(cache$season, season)) {
    cache$season <- season
    saved <- jsonlite::read_json("docs/war-room/snapshot.json")
    cache$data <- if (saved$season == season) saved else list(season = season)
    cache$checked <- list()
    cache$errors <- list()
  }
  if (saved_only) return(c(cache$data, list(loading = TRUE)))
  update <- function(key, ttl, value) {
    wait <- if (!is.null(cache$errors[[key]]) || manual) 15 else ttl
    if (now - (cache$checked[[key]] %||% 0) < wait) return()
    cache$checked[[key]] <- now
    tryCatch({
      force(value)
      cache$data[[key]] <- value
      cache$data$updated[[key]] <- now
      cache$errors[[key]] <- NULL
    }, error = function(e) {
      message("War Room ", key, ": ", conditionMessage(e))
      cache$errors[[key]] <- TRUE
    })
  }
  update("teams", 86400, war_teams(fetch("league", season), branding))
  teams <- cache$data$teams
  update("results", 20, war_results(fetch("draftResults", season), teams))
  update("players", 3600, {
    pool <- war_players(fetch("players", season), season)
    if (!length(pool)) stop("Rookie class not yet available")
    pool
  })
  update("future", 300, war_projections(fetch("futureDraftPicks", season), teams, season))
  c(cache$data, list(errors = as.list(names(cache$errors))))
}

# Feed for the GitHub Pages module. Only the fixed ADL season and endpoints are allowed.
war_room_response <- function(season, branding, manual = FALSE) {
  feed <- war_refresh(season, branding, manual = manual)
  shiny::httpResponse(200L, "application/json; charset=UTF-8",
    as.character(jsonlite::toJSON(feed, auto_unbox = TRUE, na = "null")),
    headers = list("Access-Control-Allow-Origin" = "https://themathninja.github.io",
                   "Cache-Control" = "no-store"))
}
