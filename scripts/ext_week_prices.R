# Reprice today's contract using each week's score inputs, just as in app.R.
# Share rank lookups across players and conferences. No network or browser math.
ext_week_prices <- function(players, sn, hi, curves, season, week) {
  sn <- sn[sn$season==season & sn$snapshot_week<=week,]
  stopifnot(all(seq_len(week) %in% sn$snapshot_week))
  hi <- hi[hi$season<season & hi$robust_pr %in% TRUE,]
  hi <- hi[order(-hi$season),]
  latest <- tapply(sn$snapshot_week,sn$player_id,max)
  past <- split(hi,hi$player_id)
  snaps <- split(sn,paste(sn$player_id,sn$snapshot_week))
  cache <- new.env(parent=emptyenv())
  price <- function(pos,rank,w) {
    if(is.na(rank)) return(NA_real_)
    k <- paste(pos,rank,w==0)
    if(is.null(cache[[k]])) cache[[k]] <- performance_salary(pos,rank,curves,w)
    cache[[k]]
  }
  rows <- lapply(seq_len(nrow(players)),function(i){
    x <- players[i,]
    id <- as.character(x$player_id)
    prev <- past[[id]]
    salary <- x$prev_salary
    years <- x$prev_years
    fifth <- x$fifth_year_option_salary
    lapply(0:week,function(w){
      used <- if(id %in% names(latest)) min(w,latest[[id]]) else w
      r <- snaps[[paste(id,used)]]
      robust <- isTRUE(r$robust_pr[1])
      p <- if(is.null(r)) x$player_pos else r$pos[1]
      rank <- if(is.null(r)) NA_real_ else r$pr_final[1]
      old <- if(is.null(prev)) integer() else seq_len(min(nrow(prev),2L-as.integer(robust)))
      vals <- c(price(p,rank %||% starter_floor(p),w),vapply(old,function(j)price(prev$pos[j],prev$pr_final[j],w),numeric(1)),salary*.75)
      base <- max(vals,na.rm=TRUE)
      rates <- function(option) unlist(lapply(seq_len(max(0,6-years)),function(n){
        e <- max(2.01,round_salary(base*discount_multiplier(n-as.integer(has_fifth_year_option(option)))))
        c(max(2.01,smooth_contract_salary(salary,years,n,e,w,option)),e)
      }))
      list(base=round_salary(base),used=used,rank=rank,pos=p,gp=if(is.null(r))0L else r$gp[1],
           robust=robust,prior=length(old),epv=vals[1],
           prices=rates(if(isTRUE(x$has_exercised_5yo)) fifth else NA_real_),
           option=if(isTRUE(x$fifth_year_option_available)&&is.finite(fifth))rates(fifth) else NULL)
    })
  })
  rows
}
