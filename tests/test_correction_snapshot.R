source("R/weekly_system.R")
local({
  rows <- expand.grid(franchise_id=sprintf("%04d",1:32),week=1:15,stringsAsFactors=FALSE)
  rows$season <- 2026L
  rows$franchise_score <- 100
  rows$franchise_score[rows$week==15 & rows$franchise_id=="0022"] <- 271.9
  rows$franchise_score[rows$week==15 & rows$franchise_id=="0025"] <- 242.8
  meta <- data.frame(season=2026,week=15,status="official",refreshed_at="2026-12-24 09:34:00 UTC")
  path <- tempfile()
  saveRDS(list(teams=rows,metadata=meta),path)
  old <- options(adl.validated_teams=adl_read_validated_teams(path,meta))
  stopifnot(identical(build_adl_team_week_data(2026,15),rows),
            inherits(try(build_adl_team_week_data(2026,16),silent=TRUE),"try-error"),
            inherits(try(adl_read_validated_teams(path,transform(meta,refreshed_at="old")),silent=TRUE),"try-error"))
  options(old)
  for (bad in list(rows[-1,],rows[c(1,1,3:480),],transform(rows,franchise_score=NA_real_))) {
    saveRDS(list(teams=bad,metadata=meta),path)
    stopifnot(inherits(try(adl_read_validated_teams(path,meta),silent=TRUE),"try-error"))
  }
  unlink(path)
})
