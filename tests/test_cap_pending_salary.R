source("R/cap_manager_data.R")
Sys.unsetenv("GITHUB_STEP_SUMMARY")
path <- tempfile(fileext=".json")
pending <- function() stop(errorCondition("Pending MIN salary",class="cap_roster_salary_pending"))
saved <- jsonlite::fromJSON("data/cap_manager.json")
season <- as.integer(saved$season)
stopifnot(file.copy("data/cap_manager.json",path))
before <- tools::md5sum(path)
stopifnot(identical(cap_prepare_snapshot(pending,season,path),FALSE),
          identical(before,tools::md5sum(path)))
fails <- function(fetch, year=season) inherits(try(cap_prepare_snapshot(fetch,year,path),silent=TRUE),"try-error")
stopifnot(fails(pending,season+1L),fails(function() stop("Contract Admin unavailable")),
          fails(function() list(next_season=NULL)))
for (field in c("salary","teams","time","missing")) {
  bad <- saved
  if(field=="salary") bad$roster$prev_salary[1] <- 0
  if(field=="teams") bad$teams <- bad$teams[-1,]
  if(field=="time") bad$refreshed_at <- "invalid"
  if(field=="missing") bad$roster$prev_salary <- NULL
  jsonlite::write_json(bad,path,auto_unbox=TRUE,digits=NA)
  stopifnot(fails(pending))
}
unlink(path)
stopifnot(fails(pending), isTRUE(cap_prepare_snapshot(function() saved,season,path)))
unlink(path)
