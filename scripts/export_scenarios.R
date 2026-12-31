# Produce only public simulation inputs. Never export the raw cap cache.
export_scenarios <- function(cap, players, score_week, score_date, path="docs/team-tools/views/scenarios.json") {
  season <- cap$season
  key <- function(x) paste(x$franchise,x$player_id)
  r <- cap_canonical_roster(cap$roster)
  f <- cap$next_season$roster
  stopifnot(!anyDuplicated(key(r)),!anyDuplicated(key(f)))
  index <- match(key(r),key(f))
  ext <- match(key(r),key(players))
  r$label <- names(cap_player_choice_labels(r,season))
  r$paid <- cap_paid(r)
  r$extend <- vapply(ext,function(i) !is.na(i) && length(cap_extension_years(players[i,],score_week))>0,logical(1))
  # Split and accelerated amounts are computed by the same engine as the ledger.
  drops <- lapply(seq_len(nrow(r)),function(i) {
    g <- cap_guarantee(r[i,],season)
    fifth <- if(grepl("\\+$",r$contract[i])) f$fifth_year_option_salary[index[i]] else NA_real_
    if(is.na(g) || (grepl("\\+$",r$contract[i]) && !is.finite(fifth))) return(rep(NA_real_,3))
    calc <- function(acc) cap_drop_penalty(r$prev_salary[i],r$prev_years[i],g,r$injury[i],
      as_of=as.Date(sprintf("%d-07-01",season)),accelerate=acc,fifth_year=fifth)
    p <- calc(FALSE)
    c(p$current,p$next_year,calc(TRUE)$current)
  })
  r[c("penalty","deferred","accelerated")] <- as.data.frame(do.call(rbind,drops))
  teams <- list()
  for (i in seq_len(nrow(cap$teams))) {
    t <- cap$teams[i,]
    code <- t$franchise
    n <- cap_next_outlook(cap,code)
    teams[[code]] <- list(cash=t$net_cash_received,league=n$league_cap,adjustment=n$official_adjustments,
      rows=n$roster[c("player_id","player","contract","next_years","next_salary","next_status")])
  }
  schedule <- read.csv(sprintf("data/nfl_schedule_%d.csv",season))
  kickoff <- min(as.POSIXct(schedule$kickoff_et[schedule$week==1],format="%Y-%m-%dT%H:%M:%SZ",tz="UTC"),na.rm=TRUE)
  stopifnot(is.finite(kickoff),length(teams)==32)
  pool <- cap$free_agents
  if(!is.data.frame(pool)) pool <- NULL else pool <- pool[order(pool$player),c("conference","player_id","player")]
  jsonlite::write_json(list(rosterDate=cap$refreshed_at,scoreDate=score_date,season=season,
    kickoff=as.numeric(kickoff),minimum=cap_vet_min(season+1),teams=teams,agents=pool,
    players=r[c("franchise","conference","player_id","player","prev_salary","prev_years","paid","label","extend","penalty","deferred","accelerated")]),
    path,auto_unbox=TRUE,digits=NA,na="null",null="null")
}
