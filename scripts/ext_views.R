# Reuse original EXT renderers, without starting Shiny or running its observers.
library(htmltools)
source('R/player_photos.R')
source('R/pr_rank_popovers.R')
current_season <- as.integer(season)
extension_week_current <- week
salary_curves <- curves
ext_published_score_metadata <- meta
listed_jerseys <- jsonlite::fromJSON(sprintf("docs/assets/nfl-player-jerseys-%d.json",season), simplifyVector=FALSE)
money <- function(x) ifelse(is.na(x), "--",sprintf("$%.2fm",x))
req <- function(...) invisible(NULL)
pr_history_data <- function() hi
input <- list(week=week,simulate_5yo=FALSE)
selected_player <- function() active_row
# Extract named functions and render expressions only, never source app startup.
expressions <- parse("app.R",keep.source=FALSE)
load_views <- function(exprs,names,outputs=character()){
 for(e in exprs){
  if(!is.call(e)||!identical(e[[1]],as.name("<-")))next
  key <- deparse(e[[2]])
  if(key %in% names && is.call(e[[3]]) && identical(e[[3]][[1]],as.name("function")))eval(e,.GlobalEnv)
  if(key %in% outputs){
   stopifnot(as.character(e[[3]][[1]]) %in% c("renderUI","reactive"))
   assign(sub("output\\$","",key),as.function(list(e[[3]][[2]]),envir=.GlobalEnv),.GlobalEnv)
  }
 }
}
load_views(expressions,c("server","default_fifth_year_option","has_exercised_fifth_year_option","has_available_fifth_year_option","has_ineligible_fifth_year_option","fifth_year_display_salary","format_accrued_season_ranges","rank_label","has_url","player_initials","player_age","draft_label","read_score_metadata","current_stats_finalized"))
load_views(as.list(body(server))[-1],c("priced_rank_label","true_rank_label","uses_starter_floor","deferred_points_rank","pr_summary_section","build_pr_summary","epv_math_item","salary_rank_template"),c("robust_season_rows","output$current_contract_line","output$eligibility_badge","output$pr_summary_row"))
view <- function(x){
 active_row <<- x
 list(identity=as.character(current_contract_line()),badge=as.character(eligibility_badge()),summary=as.character(pr_summary_row()))
}
pack_view <- function(x) jsonlite::base64_enc(memCompress(charToRaw(as.character(jsonlite::toJSON(x,auto_unbox=TRUE,na="null",null="null",digits=NA))),"gzip"))
# R memCompress uses zlib framing. Keep one shared bank of actual ranks.
views <- function(){
 rows <- parallel::mclapply(seq_len(nrow(players)),function(i){
   x <- players[i,]
   id <- as.character(x$player_id)
   p <- ext_player_context(x,if(is.null(byId[[id]]))sn[0,] else byId[[id]],data.frame(),if(is.null(hist[[id]]))hi[0,] else hist[[id]],week,season,historical=FALSE)
   v <- view(p)
   v$option <- isTRUE(p$has_exercised_5yo)
   v
 },mc.cores=if(.Platform$OS.type=="windows")1 else 2)
 stopifnot(!any(vapply(rows,inherits,logical(1),"try-error")))
 rows
}
positions <- c("QB","RB","WR","TE","PK","PN","DT","DE","LB","CB","S")
rank_bank <- function(v){
 points <- list()
 # A player's last robust year can predate the four visible seasons.
 links <- vapply(v,function(x)paste(x$identity,x$badge,x$summary),character(1))
 pattern <- 'data-points-position="[^"]+"[^>]*data-points-year="[0-9]+'
 hits <- unique(unlist(regmatches(links,gregexpr(pattern,links))))
 for(hit in hits)for(metric in c("total","avg")){
   pos <- strsplit(hit,'"')[[1]][2]
   year <- as.integer(sub('.*"','',hit))
   r <- pr_rank_list(hi,sn,year,pos,week,current_season,metric)
   if(!nrow(r)) next
   r$label <- vapply(seq_len(nrow(r)),function(i)pr_rank_player_label(r$player_name[i],r$player_team[i],pos),character(1))
   r$value <- formatC(r$display_value,format="f",digits=if(metric=="avg")2 else 1)
   r$value[is.na(r$display_value)] <- "--"
   points[[paste(year,pos,metric)]] <- r[,c("player_id","label","gp","value","pr_total","pr_avg","excluded")]
 }
 list(points=points,min=partial_robust_min_games(current_season,week),max=partial_robust_max_games(current_season,week))
}
salary_bank <- function(v){
 context<-salary_curve_context(week,salary_curves=curves)
 links<-vapply(v,function(x)x$summary,character(1))
 setNames(lapply(positions,function(pos){
   pattern<-paste0('data-salary-position="',pos,'"[^>]*data-salary-pr="[0-9.]+')
   hits<-unique(unlist(regmatches(links,gregexpr(pattern,links))))
   ranks<-as.numeric(sub('.*"','',hits))
   curve <- curves$rank[curves$position %in% pos & curves$salary_source %in% context$salary_source]
   list(max=max(c(4,curve),na.rm=TRUE),html=as.character(salary_rank_template(pos,ranks,week,context)))
 }),positions)
}
ext_display <- function(v=views(),bank=rank_bank(v)){
 source("scripts/ext_interactive.R")
 bank$detail <- ext_interactive()
 bank$salary <- bank$detail$regular
 bank$detail$regular <- NULL
 source("scripts/ext_week_prices.R")
 bank$weeks <- ext_week_prices(players,sn,hi,curves,season,week)
 bank$views <- v
 bank$fifth <- players$fifth_year_option_salary
 bank$floors <- setNames(lapply(positions,function(pos){
   n <- starter_floor(pos)
   list(rank=n,amount=performance_salary(pos,n,curves,week))
 }),positions)
 pack_view(bank)
}
