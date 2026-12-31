# Use the same UI renderers as the original modules. Only public presentation
# fields leave the build. No MFL reads, sessions or hosted R runtime.
suppressPackageStartupMessages(library(shiny))
source("R/player_photos.R")
source("R/cap_manager_module.R")
source("R/comp_module.R")
source("R/comp_auctions.R")
money <- function(x) ifelse(is.na(x), "—", sprintf("%s$%.2fm", ifelse(x<0,"-",""), abs(x)))
render <- function(x) as.character(htmltools::renderTags(x)$html)
export_views <- function(cap, comp, players, clean_name=nflreadr::clean_player_names) {
  dir <- "docs/team-tools/views"
  dir.create(dir,showWarnings=FALSE)
  cache <- Sys.getenv("ADL_COMP_CACHE_DIR", "data/comp_raw")
  transactions <- file.path(cache, paste0("transactions_", comp$season, ".rds"))
  if (file.exists(transactions)) {
    auction_data <- comp_auction_details(comp, readRDS(transactions))
    jsonlite::write_json(auction_data, file.path(dir, "comp-auctions.json"), auto_unbox=TRUE, na="null")
  }
  menu <- inner_join(comp$teams,comp$brands[c("franchise_name","franchise")],by="franchise_name")
  menu <- menu[order(menu$franchise),]
  stopifnot(nrow(menu)==32,!anyDuplicated(menu$franchise),all(grepl("^[A-Z]{2,3}$",menu$franchise)))
  season <- cap$season
  for (i in seq_len(nrow(menu))) {
    code <- menu$franchise[i]
    id <- menu$franchise_id[i]
    input <- list(team=code)
    index <- match(code,cap$teams$franchise)
    t <- cap$teams[index,]
    spend <- cap_spending(subset(cap$roster,franchise==code),t$adjustment,cap_vet_min(season))
    p <- cap_projection(cap$finals[index,],t$franchise_cap,cap$league_cap,spend$spending)
    cash <- cap_cash_status(t$net_cash_received,numeric(),cap$league_cap)
    outlook <- cap_next_outlook(cap,code,list(),p$projected_rollover)
    events <- comp$events[comp$events$franchise_id==id,]
    view <- list(code=code, rosterDate=cap$refreshed_at, built=comp$built_at,
      banner=render(pages_team_banner(input,function() players)),
      summary=render(pages_current(function() cap,input,function() spend,function() p,function() cash,function() t,season)),
      ledger=render(pages_weekly_ledger(function() cap,input,static=TRUE)),
      outlook=render(pages_next_season(function() outlook,function() cap,input,function() p)),
      roster=render(pages_next_roster(function() outlook,function() cap,input)),
      history=lapply(c("expenditures","space"),function(v) {
        h <- cap_history_series(cap,code,v)
        split(h$value,h$series)
      }),
      comp=render(pages_dashboard(function() comp,list(team=id),function() comp$brands,clean_name)),
      events=paste(capture.output(write.csv(events,row.names=FALSE)),collapse="\r\n"))
    stopifnot(grepl("comp-ledger",view$comp),grepl("cap-equation",view$summary))
    jsonlite::write_json(view,file.path(dir,paste0(code,".json")),auto_unbox=TRUE,digits=NA,na="null")
  }
}
