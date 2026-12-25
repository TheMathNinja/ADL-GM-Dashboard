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

war_college <- function(p, season) {
  school <- p$college %||% ""
  # The Vikings and Packers list the colleges missing from these 2026 MFL profiles.
  if (!nzchar(school) && season == 2026) {
    school <- switch(as.character(p$id), "17753" = "James Madison", "17765" = "Miami (FL)", "")
  }
  switch(school,
    "Colordado State" = "Colorado State", "Culvr-Stck" = "Culver-Stockton College",
    "Miami" = , "Miami (Fla.)" = "Miami (FL)", "Miami (Ohio)" = "Miami (OH)",
    "Mississippi" = "Ole Miss", "Minnesota State-Moorhead" = "Minnesota St Moorhead",
    "Kenya" = , "Nigeria" = "", school)
}

war_players <- function(data, season) {
  players <- Filter(function(p) identical(p$draft_year, as.character(season)) &&
    p$position %in% c("QB","RB","WR","TE","PK","PN","DT","DE","LB","CB","S"), data$player)
  # MFL's draft_pick is the pick WITHIN the NFL round.
  lapply(players, function(p) list(id = p$id, name = sub("^([^,]+), (.*)$", "\\2 \\1", p$name),
    pos = p$position, nfl = mfl_player_team(p$draft_team %||% p$team),
    school = war_college(p, season),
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

# MFL accounts for skipped and commissioner-corrected picks in its report.
# Subtracting consecutive pick timestamps can even give a negative duration.
war_wait_report <- function(season, unit) {
  stopifnot(unit %in% names(war_conferences))
  response <- httr::GET(sprintf("https://www.myfantasyleague.com/%d/options", season),
    query = list(L = "60206", O = "17", DISPLAY = unit), httr::timeout(4),
    httr::user_agent("ADL GM Dashboard War Room"))
  httr::stop_for_status(response)
  xml2::read_html(httr::content(response, as = "raw"),
    options = c("RECOVER", "NOERROR", "NOWARNING", "NONET"))
}

war_wait_rows <- function(doc, teams, conf, picks) {
  rows <- xml2::xml_find_all(doc, paste0(
    "//table[caption[normalize-space(.)='Average Time Waiting To Make Pick']]",
    "//tr[td[@class='franchisename']]"))
  duration <- function(text) {
    if (text %in% c("-", "0")) return(0)
    stopifnot(grepl("^[0-9]+ (second|minute|hour|day)s?$", text))
    parts <- strsplit(text, " ", fixed = TRUE)[[1]]
    as.numeric(parts[1]) * switch(sub("s$", "", parts[2]), second=1, minute=60, hour=3600, day=86400)
  }
  counts <- table(vapply(picks, "[[", "", "owner"))
  out <- list()
  for (row in rows) {
    link <- xml2::xml_find_first(row, "./td[1]/a")
    id <- sub("^franchise_([0-9]{4}).*$", "\\1", xml2::xml_attr(link, "class"))
    team <- teams[[id]]
    stopifnot(identical(team$conf, conf), is.null(out[[team$code]]))
    fields <- trimws(xml2::xml_text(xml2::xml_find_all(row, "./td[@class='points']")))
    stopifnot(length(fields) == 3L, grepl("^[0-9]+$", fields[3]))
    n <- as.integer(fields[3])
    if (!n) next
    stopifnot(team$code %in% names(counts), counts[[team$code]] == n)
    out[[team$code]] <- list(total = duration(fields[1]), average = duration(fields[2]), picks = n)
  }
  stopifnot(length(out) > 0L, setequal(names(out), names(counts)))
  out
}

# Fetch once per changed conference, independent of how many GMs are watching.
war_update_waits <- function(cache, results, fetch, now) {
  for (unit in names(war_conferences)) {
    conf <- war_conferences[[unit]]
    made <- Filter(function(p) nzchar(p$player), results[[conf]])
    if (identical(cache$wait_picks[[conf]], made)) next
    if (!length(made) || now < (cache$wait_retry[[conf]] %||% 0)) next
    report <- tryCatch(war_wait_rows(fetch(cache$season, unit), cache$data$teams, conf, made),
      error = function(e) NULL)
    if (is.null(report)) {
      cache$wait_retry[[conf]] <- now + 60
      next
    }
    cache$data$waits[[conf]] <- report
    cache$wait_picks[[conf]] <- made
  }
}

# MFL's per-conference XML supplies clock state missing from the JSON export.
# Only read the league's known static results path and retain numeric metadata.
war_clock_status <- function(unit, season) {
  url <- unit$static_url %||% ""
  path <- sprintf("/fflnetdynamic%d/60206_%s_draft_results.xml", season, unit$unit)
  if (!grepl("^https://www[0-9]+[.]myfantasyleague[.]com/", url) ||
      !identical(sub("^https://[^/]+", "", url), path)) return(NULL)
  response <- httr::GET(url, httr::config(followlocation = 0L), httr::timeout(3),
    httr::user_agent("ADL GM Dashboard War Room"))
  httr::stop_for_status(response)
  root <- xml2::xml_root(xml2::read_xml(httr::content(response, as = "raw"), options = "NONET"))
  stopifnot(xml2::xml_name(root) == "draftResults")
  keys <- c("over", "paused", "stopped", "resumed", "last_pick_time")
  setNames(lapply(keys, function(key) as.numeric(xml2::xml_attr(root, key, default = "0"))), keys)
}

war_clock <- function(picks, settings, status) {
  if (isTRUE(status$over == 1)) return(list(over = TRUE))
  if (isTRUE(status$paused > 0) || isTRUE(status$stopped > (status$resumed %||% 0)))
    return(list(state = "Paused"))
  if (is.null(settings)) return(list(state = "Unavailable"))
  if (!startsWith(settings$draftTimer %||% "", "ON")) return(list(state = "No timer"))
  limit <- settings$draftLimitHours %||% ""
  if (!grepl("^[0-9]+:[0-5][0-9]$", limit)) return(list(state = "Unavailable"))
  seconds <- sum(as.numeric(strsplit(limit, ":", fixed = TRUE)[[1]]) * c(3600, 60))
  if (seconds <= 0) return(list(state = "No timer"))
  made <- Filter(function(p) nzchar(p$player), picks)
  last <- if (length(made)) tail(made, 1)[[1]]$time else 0
  start <- max(last, status$last_pick_time %||% 0, na.rm = TRUE)
  if (start <= 0) return(list(state = if (length(made)) "Unavailable" else "Not started"))

  # Convert recurring Eastern quiet hours into epoch intervals, including overnight
  # windows and picks made while the clock is suspended.
  pauses <- list()
  hours <- settings$draftTimerSusp %||% ""
  if (grepl("^([01]?[0-9]|2[0-3]) ([01]?[0-9]|2[0-3])$", hours)) {
    h <- as.integer(strsplit(hours, " ", fixed = TRUE)[[1]])
    if (h[1] != h[2]) {
      zone <- "America/New_York"
      date <- as.Date(as.POSIXct(start, origin = "1970-01-01", tz = zone), tz = zone)
      at <- function(day, hour) as.numeric(as.POSIXct(sprintf("%s %02d:00:00", day, hour), tz = zone))
      pauses <- lapply(-1:1, function(offset) {
        day <- date + offset
        c(at(day, h[1]), at(day + (h[2] < h[1]), h[2]))
      })
    }
  }
  list(start = start, limit = seconds, pauses = pauses, estimated = is.null(status))
}

war_order <- function(season, path = "docs/playoff-picture/index.html") {
  html <- paste(readLines(path, warn = FALSE), collapse = "")
  stopifnot(grepl(paste("ADL", season, "Playoff Picture"), html, fixed = TRUE))
  start <- regexpr("const draft=", html, fixed = TRUE)
  stopifnot(start > 0)
  payload <- substring(html, start + attr(start, "match.length"))
  jsonlite::fromJSON(strsplit(payload, ";const ", fixed = TRUE)[[1]][1], simplifyVector = FALSE)
}

# Keep one record per original right, without exposing raw franchise records.
war_rights <- function(future, teams, season) {
  rights <- list()
  for (club in future$franchise) {
    owner <- teams[[club$id]]
    for (pick in club$futureDraftPick) {
      year <- as.character(pick$year)
      if (as.integer(year) <= season) next
      from <- teams[[pick$originalPickFor]]
      round <- as.integer(pick$round)
      stopifnot(!is.null(owner), !is.null(from), identical(owner$conf, from$conf), round %in% 1:5)
      key <- paste(from$code, round)
      if (!is.null(rights[[year]][[key]])) stop("Duplicate future pick")
      rights[[year]][[key]] <- list(owner = owner$code, from = from$code, round = round)
    }
  }
  if (!length(rights) || any(lengths(rights) != 5L * length(teams))) stop("Incomplete future ownership")
  lapply(rights, unname)
}

war_projections <- function(rights, teams, season, forecast = war_order(season),
                            comp = readRDS("data/comp_picks.rds")) {
  stopifnot(comp$award_year == season + 1)
  first <- rights[[as.character(season + 1)]]
  if (!length(first)) stop("No next-year ownership records")
  owners <- setNames(vapply(first, "[[", "", "owner"),
                     vapply(first, function(p) paste(p$from, p$round), ""))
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
        owner <- owners[[paste(from, round)]]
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
                        now = as.numeric(Sys.time()), manual = FALSE, saved_only = FALSE,
                        fetch_waits = war_wait_report) {
  if (!identical(cache$season, season)) {
    cache$season <- season
    saved <- jsonlite::read_json("docs/war-room/snapshot.json")
    cache$data <- if (saved$season == season) saved else list(season = season)
    cache$settings <- NULL
    cache$wait_picks <- cache$wait_retry <- list()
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
  drafting <- any(vapply(cache$data$results, function(rows)
    any(vapply(rows, function(p) !nzchar(p$player), logical(1))), logical(1)))
  update("teams", if (drafting) 300 else 86400, {
    league <- fetch("league", season)
    clubs <- war_teams(league, branding)
    cache$settings <- league[c("draftTimer", "draftLimitHours", "draftTimerSusp")]
    clubs
  })
  teams <- cache$data$teams
  update("results", 20, {
    raw <- fetch("draftResults", season)
    results <- war_results(raw, teams)
    clocks <- list()
    for (unit in raw$draftUnit) {
      conf <- unname(war_conferences[unit$unit])
      if (is.na(conf)) next
      rows <- results[[conf]]
      if (length(rows) == 96L && all(vapply(rows, function(p) nzchar(p$player), logical(1)))) next
      status <- tryCatch(war_clock_status(unit, season), error = function(e) NULL)
      clocks[[conf]] <- war_clock(rows, cache$settings, status)
    }
    cache$data$clocks <- clocks
    war_update_waits(cache, results, fetch_waits, now)
    results
  })
  update("players", 3600, {
    pool <- war_players(fetch("players", season), season)
    if (!length(pool)) stop("Rookie class not yet available")
    pool
  })
  update("future", 300, {
    rights <- war_rights(fetch("futureDraftPicks", season), teams, season)
    if (!all(names(cache$data$rights) %in% names(rights))) stop("Missing future draft year")
    # Ownership remains useful during the live draft even before projections exist.
    cache$data$rights <- rights
    war_projections(rights, teams, season)
  })
  c(cache$data, list(errors = as.list(names(cache$errors))))
}

# Feed for the GitHub Pages module. Only the fixed ADL season and endpoints are allowed.
war_room_response <- function(season, branding, manual = FALSE) {
  feed <- war_refresh(season, branding, manual = manual)
  feed$serverTime <- as.numeric(Sys.time())
  shiny::httpResponse(200L, "application/json; charset=UTF-8",
    as.character(jsonlite::toJSON(feed, auto_unbox = TRUE, na = "null")),
    headers = list("Access-Control-Allow-Origin" = "https://themathninja.github.io",
                   "Cache-Control" = "no-store"))
}
