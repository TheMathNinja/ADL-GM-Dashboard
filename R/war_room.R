# Public MFL exports only. Never send franchise records or draft comments to the browser.
war_conferences <- c(CONFERENCE00 = "NFC", CONFERENCE01 = "AFC")

war_mfl <- function(endpoint, season) {
  query <- list(TYPE = endpoint, L = "60206", JSON = "1")
  if (endpoint == "players") query$DETAILS <- "1"
  if (endpoint == "transactions") query$TRANS_TYPE <- "TRADE"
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

war_player_name <- function(p) sub("^([^,]+), (.*)$", "\\2 \\1", p$name)

war_player_names <- function(data) {
  setNames(vapply(data$player, war_player_name, ""), vapply(data$player, "[[", "", "id"))
}

war_players <- function(data, season) {
  players <- Filter(function(p) identical(p$draft_year, as.character(season)) &&
    p$position %in% c("QB","RB","WR","TE","PK","PN","DT","DE","LB","CB","S"), data$player)
  # MFL's draft_pick is the pick WITHIN the NFL round.
  lapply(players, function(p) list(id = p$id, name = war_player_name(p),
    pos = p$position, nfl = mfl_player_team(p$draft_team %||% p$team),
    school = war_college(p, season),
    round = as.integer(p$draft_round %||% NA), pick = as.integer(p$draft_pick %||% NA)))
}

# The season-specific MFL log starts at league rollover. Only publish completed
# deals and structured assets, never comments, trade proposals or owner data.
war_trades <- function(data, teams, season, player_names) {
  out <- list(NFC = list(), AFC = list())
  parse_assets <- function(raw, conf) {
    tokens <- strsplit(raw %||% "", ",", fixed = TRUE)[[1]]
    lapply(tokens[nzchar(tokens)], function(token) {
      # DP uses zero-based round and slot, including compensatory selections.
      if (grepl("^DP_[0-4]_[0-9]+$", token)) {
        parts <- as.integer(strsplit(token, "_", fixed = TRUE)[[1]][2:3]) + 1L
        stopifnot(parts[2] %in% 1:32)
        return(list(year = season, slot = sprintf("%d.%02d", parts[1], parts[2])))
      }
      # FP keeps the original franchise even when the right is traded again.
      if (grepl("^FP_[0-9]{4}_[0-9]{4}_[1-5]$", token)) {
        parts <- strsplit(token, "_", fixed = TRUE)[[1]]
        original <- teams[[parts[2]]]
        stopifnot(identical(original$conf, conf))
        return(list(year = as.integer(parts[3]), round = as.integer(parts[4]), from = original$code))
      }
      if (grepl("^[0-9]+$", token)) {
        name <- unname(player_names[token])
        return(list(player = if (length(name) && !is.na(name)) name else paste0("MFL #", token)))
      }
      if (grepl("^(DP|FP)_", token)) stop("Unknown MFL pick format")
      list(other = TRUE)
    })
  }
  for (tx in data$transaction) {
    if (!identical(tx$type, "TRADE")) next
    a <- teams[[tx$franchise]]
    b <- teams[[tx$franchise2]]
    conf <- a$conf
    stopifnot(!is.null(conf), identical(conf, b$conf))
    to_a <- parse_assets(tx$franchise2_gave_up, conf)
    to_b <- parse_assets(tx$franchise1_gave_up, conf)
    if (!any(vapply(c(to_a, to_b), function(p)
      (p$year %||% 0) %in% c(season, season + 1), logical(1)))) next
    time <- as.numeric(tx$timestamp)
    stopifnot(length(time) == 1, is.finite(time), time > 0)
    out[[conf]][[length(out[[conf]]) + 1L]] <- list(time = time, sides = list(
      list(team = a$code, receives = to_a), list(team = b$code, receives = to_b)))
  }
  lapply(out, function(rows) rows[order(vapply(rows, "[[", numeric(1), "time"), decreasing = TRUE)])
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
      row <- list(slot = sprintf("%d.%02d", round, number), owner = team$code, origin = origin,
        player = id, time = time)
      if (id != "0000" && grepl("Timer expired: Pick skipped", note, fixed = TRUE))
        row$timeoutCorrection <- TRUE
      row
    })
    slots <- vapply(rows, "[[", "", "slot")
    stopifnot(!anyDuplicated(slots), length(rows) <= 96L)
    result[[conf]] <- rows[order(slots)]
  }
  result
}

# Use the league's Eastern suspension for both the live clock and elapsed waits.
war_pauses <- function(start, end, settings) {
  hours <- settings$draftTimerSusp %||% "01 08"
  if (!grepl("^([01]?[0-9]|2[0-3]) ([01]?[0-9]|2[0-3])$", hours)) return(list())
  h <- as.integer(strsplit(hours, " ", fixed = TRUE)[[1]])
  if (h[1] == h[2]) return(list())
  zone <- "America/New_York"
  date <- function(t) as.Date(as.POSIXct(t, origin = "1970-01-01", tz = zone), tz = zone)
  at <- function(day, hour) as.numeric(as.POSIXct(sprintf("%s %02d:00:00", day, hour), tz = zone))
  days <- seq(date(start) - 1, date(end) + 1, by = "day")
  Map(c, at(days, h[1]), at(days + (h[2] < h[1]), h[2]))
}

# MFL's summary truncates hours/days and includes suspended time. Compute the
# cumulative active clock once, then take differences in draft order.
war_waits <- function(results, settings) {
  lapply(results, function(rows) {
    made <- Filter(function(p) nzchar(p$player), rows)
    if (!length(made)) return(list())
    times <- vapply(made, "[[", numeric(1), "time")
    if (any(!is.finite(times) | times <= 0)) return(list())
    zone <- "America/New_York"
    first <- as.POSIXct(times[1], origin = "1970-01-01", tz = zone)
    # ADL bylaws IX-B: both conferences open at 8 a.m. Eastern.
    start <- as.numeric(as.POSIXct(format(first, "%Y-%m-%d 08:00:00", tz = zone), tz = zone))
    elapsed <- pmax(0, times - start)
    for (pause in war_pauses(start, max(times), settings)) {
      elapsed <- elapsed - pmax(0, pmin(times, pause[2]) - max(start, pause[1]))
    }
    # A commissioner replacement can be stamped after subsequent picks.
    # Cap it at the expired round timer, never charging later picks twice.
    for (i in which(vapply(made, function(p) isTRUE(p$timeoutCorrection), logical(1)))) {
      round <- as.integer(substr(made[[i]]$slot, 1, 1))
      previous <- if (i == 1L) 0 else elapsed[i - 1L]
      elapsed[i] <- min(elapsed[i:length(made)], previous + c(7, 6, 4, 4, 4)[round] * 3600)
    }
    seconds <- diff(c(0, cummax(elapsed)))
    groups <- split(seconds, vapply(made, "[[", "", "owner"))
    lapply(groups, function(x) list(total = sum(x), average = mean(x), picks = length(x)))
  })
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

  pauses <- war_pauses(start, start, settings)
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
                        now = as.numeric(Sys.time()), manual = FALSE, saved_only = FALSE) {
  if (!identical(cache$season, season)) {
    cache$season <- season
    saved <- jsonlite::read_json("docs/war-room/snapshot.json")
    cache$data <- if (saved$season == season) saved else list(season = season)
    cache$settings <- NULL
    cache$trade_names <- NULL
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
    cache$data$waits <- war_waits(results, cache$settings)
    results
  })
  update("players", 3600, {
    raw <- fetch("players", season)
    cache$trade_names <- war_player_names(raw)
    pool <- war_players(raw, season)
    if (!length(pool)) stop("Rookie class not yet available")
    pool
  })
  update("trades", if (drafting) 20 else 300, {
    if (is.null(cache$trade_names) && !is.null(cache$data$trades)) stop("Player directory unavailable")
    war_trades(fetch("transactions", season), teams, season, cache$trade_names)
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
