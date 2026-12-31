# Pure local export. Keep the same scoring context and rounding as the hosted tools.
suppressPackageStartupMessages(library(dplyr))
source("R/ext_engine.R")
source("R/ext_player_context.R")
source("R/cap_manager_engine.R")
read <- function(name) readr::read_csv(paste0("data/",name,".csv"),show_col_types=FALSE,num_threads=1)
meta <- read("score_metadata")
season <- meta$season[1]
# Publish the latest completed snapshot for estimates, retaining its official cutoff.
week <- min(16L, as.integer(meta$week[1]))
official_week <- min(16L, as.integer(meta$official_week[1]))
stopifnot(official_week >= 0L, official_week <= week,
          official_week == week || (meta$status[1] == "unofficial" && meta$unofficial_week[1] == week))
options(adl.pr_starter_floor_season=season)
players <- read("ext_candidates")
curves <- read("salary_curves")
sn <- read("pr_weekly_snapshots")
hi <- read("pr_history")
stopifnot(any(sn$season == season & sn$snapshot_week == week))
byId <- split(sn,sn$player_id)
hist <- split(hi,hi$player_id)
cap <- jsonlite::fromJSON("data/cap_manager.json")
comp <- readRDS("data/comp_picks.rds")
brands <- unique(players[c("franchise_name","franchise")])
visuals <- players[!duplicated(players$player_team),c("player_team","team_logo_espn","team_color","team_color2")]
brands$player_team <- mfl_player_team(brands$franchise)
comp$brands <- left_join(brands,visuals,by="player_team")
threshold <- function(p) as.numeric(sub("$","",comp$thresholds$thresholds$Salary[comp$thresholds$thresholds[["ADL Percentile"]] == p],fixed=TRUE))
comp$rates <- c(threshold(90),threshold(80),comp$thresholds$meta$cfa_cutoff_m)
stopifnot(week %in% 1:16,season==cap$season,comp$season==season,nrow(comp$teams)==32,
          length(unique(cap$teams$franchise))==32,nrow(cap$finals)==32,ncol(cap$finals)==17,
          nrow(players)>0,all(cap$teams$franchise %in% players$franchise))
tools <- lapply(seq_len(nrow(cap$teams)),function(i){
  team <- cap$teams[i,]
  roster <- subset(cap$roster,franchise==team$franchise)
  stopifnot(nrow(roster)>0)
  roster$paid <- cap_paid(roster)
  totals <- cap_spending(roster,team$adjustment,cap_vet_min(season))
  proj <- cap_projection(cap$finals[i,],team$franchise_cap,cap$league_cap,totals$spending)
  list(id=team$franchise,limit=team$franchise_cap,adjustment=team$adjustment,
       roster=roster[,c("player_id","player","prev_salary","prev_years","paid","roster_status")],
       finals=cap$finals[i,],spend=totals,projection=proj)
})
quotes <- lapply(seq_len(nrow(players)),function(i){
  x <- players[i,]
  id <- as.character(x$player_id)
  row <- ext_player_context(x,if(is.null(byId[[id]])) sn[0,] else byId[[id]],data.frame(),if(is.null(hist[[id]])) hi[0,] else hist[[id]],week,season,historical=FALSE)
  opt <- if(isTRUE(row$has_exercised_5yo)) row$fifth_year_option_salary else NA_real_
  prices <- function(option) lapply(seq_len(max(0,6-as.integer(row$prev_years))),function(y){
    q <- extension_breakdown(row,y,week,curves,fifth_year_option=option)
    stopifnot(is.finite(q$new_salary))
    c(y,q$new_salary,q$extended_years_salary,q$base_epv)
  })
  list(photo=x$player_headshot,contract=x$contract,id=id,team=x$franchise,name=x$player,conference=x$conference,salary=x$prev_salary,
       years=x$prev_years,note=x$eligibility_note,prices=prices(opt),
       option=if(isTRUE(row$fifth_year_option_available)&&is.finite(row$fifth_year_option_salary))prices(row$fifth_year_option_salary) else NULL)
})
result <- list(season=season,week=week,officialWeek=official_week,scoreDate=meta$refreshed_at[1],rosterDate=cap$refreshed_at,
               minimum=cap_vet_min(season),leagueCap=cap$league_cap,teams=tools,quotes=quotes,
               comp=comp[c("brands","salary_source","salary_as_of","rates","award_year","built_at","teams","events","below_threshold_events","cancel","conferences")])
source("scripts/ext_views.R")
result$extDisplay <- ext_display()
# Sidebar reference data only. Keep the pricing snapshot unchanged.
schedule_file <- sprintf("data/nfl_schedule_%d.csv", season)
if (file.exists(schedule_file)) {
  games <- read.csv(schedule_file, stringsAsFactors=FALSE)
  games <- games[games$season == season & games$week %in% 1:18, ]
  bye <- games[games$is_bye %in% TRUE, ]
  played <- hi[hi$season == season, ]
  result$extCalendar <- list(
    byes=as.list(setNames(bye$week, bye$mfl_team)),
    gp=as.list(setNames(played$gp, as.character(played$player_id))),
    kickoffs=as.list(setNames(games$kickoff_label,paste(games$mfl_team,games$week,sep="-"))),
    firstThursday=as.character(min(as.Date(games$kickoff_et[games$week==1],format="%Y-%m-%d"),na.rm=TRUE))
  )
}
jsonlite::write_json(result,"docs/team-tools/board.json",auto_unbox=TRUE,digits=NA,na="null",null="null")
source("scripts/export_manager_views.R")
export_views(cap,comp,players)
source("scripts/export_scenarios.R")
export_scenarios(cap,players,meta$week[1],result$scoreDate)
