# Qualification and consolation draft order freeze at Week 12. Scores after
# elimination must never change a team's draft tiebreaker.
adl_postseason_replay <- function(regular, scores, through_week, potential) {
  n <- nrow(regular)
  stopifnot(n == 32L, identical(dim(scores), dim(potential)), nrow(scores) == n, ncol(scores) >= 17L,
            through_week >= 12L, through_week <= 17L)
  if (any(!is.finite(regular$points_for)) || any(!is.finite(regular$potential_points)) ||
      (through_week > 12L && any(!is.finite(potential[, 13:through_week, drop=FALSE]))) ||
      (through_week > 12L && any(!is.finite(scores[, 13:through_week, drop=FALSE])))) {
    stop("Incomplete postseason scores.")
  }
  ap <- regular$ap_wins_total
  # Compare cumulative scores in integer tenths, including exact points ties.
  pf <- round(10 * regular$points_for)
  pot <- round(10 * regular$potential_points)
  frozen_week <- rep(12L, n)
  stage <- ifelse(regular$seed > 7L, 0L, 4L)
  status <- ifelse(stage == 0L, "Consolation", "Still alive")
  # Reverse seed is only a provisional ordering for teams still alive.
  rank_group <- function(ids) ids[order(-ap[ids], -pf[ids], -pot[ids])]
  alive <- lapply(split(seq_len(n), regular$conference), function(ids) rank_group(ids[regular$seed[ids] <= 7L]))
  wc <- lapply(alive, function(ids) list(c(ids[2], ids[7]), c(ids[3], ids[6]), c(ids[4], ids[5])))
  if (through_week > 12L) for (w in 13:through_week) {
    # Pairings and home-field ties use seeds ENTERING the round.
    pairs <- if (w == 14L) wc else if (w %in% c(15L, 16L)) lapply(alive, function(ids) {
      ids <- rank_group(ids)
      if (length(ids) == 4L) list(ids[c(1,4)], ids[c(2,3)]) else list(ids)
    }) else NULL
    losers <- integer()
    if (!is.null(pairs)) for (conf in names(pairs)) {
      winners <- integer()
      for (pair in pairs[[conf]]) {
        value <- if (w == 14L) rowSums(scores[, 13:14, drop=FALSE]) else scores[,w]
        # Opponents remain fixed across Wild Card legs, but the displayed
        # home-field seed updates weekly from cumulative All-Play.
        winner <- if (abs(value[pair[1]] - value[pair[2]]) < 1e-8) rank_group(pair)[1] else pair[which.max(value[pair])]
        winners <- c(winners, winner); losers <- c(losers, setdiff(pair, winner))
      }
      alive[[conf]] <- if (w == 14L) c(alive[[conf]][1], winners) else winners
    }
    # Rank against all 32 teams. Include this round for its losers, then
    # freeze all three criteria before any placement scores are added.
    active <- which(status == "Still alive")
    credits <- rank(scores[,w], ties.method="average") - 1
    ap[active] <- ap[active] + credits[active]
    pf[active] <- pf[active] + round(10 * scores[active,w])
    pot[active] <- pot[active] + round(10 * potential[active,w])
    frozen_week[active] <- w
    if (length(losers)) {
      stage[losers] <- w - 13L
      status[losers] <- c("Wild Card exit", "Divisional exit", "Conference runner-up")[w-13L]
    }
    if (w == 16L) {
      champs <- unlist(alive, use.names=FALSE)
      status[champs] <- "Conference champion"
    }
  }
  pick <- numeric(n)
  for (ids in split(seq_len(n), regular$conference)) {
    non <- ids[stage[ids] == 0L]
    non <- non[order(regular$potential_points[non])]
    playoff <- ids[stage[ids] > 0L]
    # Same-round ties follow the seed hierarchy: AP, actual points, potential.
    playoff <- playoff[order(stage[playoff], ap[playoff], pf[playoff], pot[playoff])]
    pick[c(non, playoff)] <- seq_along(ids)
  }
  data.frame(franchise_id=regular$franchise_id, currentPick=pick, status=status,
             final=status != "Still alive",
             apPct=ap / (31 * frozen_week), apThrough=frozen_week,
             potentialPPG=regular$potential_points / 12)
}

adl_build_postseason_draft <- function(regular, season, through_week) {
  scores <- potential <- matrix(NA_real_, 32, 17)
  if (through_week > 12L) {
    weekly <- readr::read_csv("data/weekly_team_metrics.csv",
                              col_types = readr::cols(franchise_id = readr::col_character()),
                              show_col_types = FALSE)
    weekly <- weekly[weekly$season == season & weekly$week %in% 13:through_week, ]
    team <- match(weekly$franchise_id, sprintf("%04d", as.integer(regular$franchise_id)))
    if (anyNA(team) || anyDuplicated(weekly[c("franchise_id", "week")])) {
      stop("Invalid team or duplicate postseason score in the shared weekly source.")
    }
    scores[cbind(team, weekly$week)] <- weekly$franchise_score
    potential[cbind(team, weekly$week)] <- weekly$potential_points
  }
  adl_postseason_replay(regular, scores, through_week, potential)
}
