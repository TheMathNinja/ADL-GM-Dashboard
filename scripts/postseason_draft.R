# Qualification and potential points are frozen at Week 12. Scores after
# elimination must never change a team's draft tiebreaker.
adl_postseason_replay <- function(regular, scores, through_week) {
  n <- nrow(regular)
  stopifnot(n == 32L, nrow(scores) == n, ncol(scores) >= 17L,
            through_week >= 12L, through_week <= 17L)
  if (any(!is.finite(regular$points_for)) ||
      (through_week > 12L && any(!is.finite(scores[, 13:through_week, drop=FALSE])))) {
    stop("Incomplete postseason scores.")
  }
  ap <- regular$ap_wins_total
  pf <- regular$points_for
  frozen_ap <- ap; frozen_week <- rep(12L, n)
  stage <- ifelse(regular$seed > 7L, 0L, 4L)
  status <- ifelse(stage == 0L, "Consolation", "Still alive")
  # Reverse seed is only a provisional ordering for teams still alive.
  rank_group <- function(ids) ids[order(-ap[ids], -pf[ids], -regular$potential_points[ids])]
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
    ap <- ap + rank(scores[,w], ties.method="average") - 1
    pf <- pf + scores[,w]
    if (length(losers)) {
      stage[losers] <- w - 13L
      status[losers] <- c("Wild Card exit", "Divisional exit", "Conference runner-up")[w-13L]
      frozen_ap[losers] <- ap[losers]; frozen_week[losers] <- w
    }
    if (w == 16L) {
      champs <- unlist(alive, use.names=FALSE)
      status[champs] <- "Conference champion"
      frozen_ap[champs] <- ap[champs]; frozen_week[champs] <- 16L
    }
  }
  active <- which(status == "Still alive")
  frozen_ap[active] <- ap[active]; frozen_week[active] <- through_week
  pick <- numeric(n)
  for (ids in split(seq_len(n), regular$conference)) {
    non <- ids[stage[ids] == 0L]
    non <- non[order(regular$potential_points[non])]
    playoff <- ids[stage[ids] > 0L]
    # Same-round ties follow the seed hierarchy: AP, actual points, potential.
    # Actual points must also be frozen at the elimination week.
    frozen_pf <- vapply(playoff, function(i) {
      regular$points_for[i] + if (frozen_week[i] > 12L) sum(scores[i, 13:frozen_week[i]]) else 0
    }, numeric(1))
    playoff <- playoff[order(stage[playoff], frozen_ap[playoff], frozen_pf, regular$potential_points[playoff])]
    pick[c(non, playoff)] <- seq_along(ids)
  }
  data.frame(franchise_id=regular$franchise_id, currentPick=pick, status=status,
             final=status != "Still alive",
             apPct=frozen_ap / (31 * frozen_week), apThrough=frozen_week,
             potentialPPG=regular$potential_points / 12)
}

adl_build_postseason_draft <- function(regular, season, through_week) {
  scores <- matrix(NA_real_, 32, 17)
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
  }
  adl_postseason_replay(regular, scores, through_week)
}
