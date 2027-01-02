# Keep hypothetical contracts out of the signed roster and the cap export.
ext_interactive <- function() {
  fa <- anti_join(read("ext_free_agents"),players,by=c("conference","player_id"))
  stopifnot(!anyDuplicated(fa[c("conference","player_id")]))
  agents <- data.frame(id=as.character(fa$player_id),conference=fa$conference,name=fa$player,
                       note=fa$eligibility_note,team="Free Agents",free=TRUE)
  agents$identity <- vapply(seq_len(nrow(fa)),function(i){
    active_row <<- fa[i,]
    as.character(current_contract_line())
  },character(1))
  message("Free agent identities ready")
  pool <- function(r){
    r <- as.data.frame(r)
    r <- r[!duplicated(r$player_id),]
    r$label <- mapply(pr_rank_player_label,r$player_name,r$player_team,r$pos,USE.NAMES=FALSE)
    r$total <- formatC(r$total_points,format="f",digits=1)
    r$avg <- formatC(r$ppg,format="f",digits=2)
    r$avg[is.na(r$ppg)] <- "--"
    r[,c("player_id","label","gp","total","avg","pr_total","pr_avg","pr_final","robust_pr","pos")]
  }
  scored <- sn[sn$season==season & sn$snapshot_week<=week,]
  pools <- lapply(seq_len(week),function(w)list(
     rows=pool(scored[scored$snapshot_week==w,]),
     min=partial_robust_min_games(current_season,w),max=partial_robust_max_games(current_season,w)))
  prior <- hi[hi$season<season,]
  history <- prior[prior$robust_pr %in% TRUE,c("player_id","season","pos","pr_avg","pr_total","pr_final","gp")]
  history <- history[order(-history$season),]
  priorPools <- lapply(split(prior,prior$season),pool)
  message("Rank pools ready")
  costs <- function(w){
    context <- salary_curve_context(w,salary_curves=curves)
    setNames(lapply(positions,function(p){
      r <- bind_rows(scored,prior)
      r <- r[r$pos==p,]
      ranks <- sort(unique(c(r$pr_total,r$pr_avg,r$pr_final,starter_floor(p))))
      vals <- vapply(ranks,function(n)performance_salary_unfloored(p,n,curves,w),numeric(1))
      curve <- curves$rank[curves$position %in% p & curves$salary_source %in% context$salary_source]
      list(max=max(c(4,curve),na.rm=TRUE),values=as.list(setNames(vals,ranks)),
           html=as.character(salary_rank_template(p,ranks,w,context)))
    }),positions)
  }
  list(agents=agents,pools=pools,history=history,priorPools=priorPools,
       offseason=costs(0L),regular=costs(1L))
}
