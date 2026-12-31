# Publish only the filtered War Room model, never raw league or trade records.
source("R/ext_engine.R")
source("R/nfl_teams.R")
source("R/war_room.R")

publish_war_board <- function(board, path, season) {
  stopifnot(length(board$errors)==0L, board$season==season,
            length(board$teams)==32L, length(board$players)>0L,
            all(c("NFC","AFC") %in% names(board$results)),
            all(c("NFC","AFC") %in% names(board$future)),
            length(board$rights)>0L, length(board$nflRoundStarts)==7L,
            all(c("results","future","trades","teams","players") %in% names(board$updated)))
  # A saved draft clock cannot attest to a live timer.
  fields <- c("season","nflRoundStarts","teams","results","waits","players",
              "future","rights","trades","updated")
  stopifnot(all(fields %in% names(board)))
  tmp <- tempfile(tmpdir=dirname(path))
  on.exit(unlink(tmp))
  jsonlite::write_json(board[fields],tmp,auto_unbox=TRUE,na="null",digits=NA)
  stopifnot(length(jsonlite::read_json(tmp)$teams)==32L,file.rename(tmp,path))
}

if (sys.nframe()==0L) {
  season <- read.csv("data/score_metadata.csv",nrows=1)$season[[1]]
  board <- war_refresh(season,read.csv("data/ext_candidates.csv"))
  if (!length(board$nflRoundStarts)) stop("Prepare the new season draft baseline first")
  publish_war_board(board,"docs/war-room/snapshot.json",season)
}
