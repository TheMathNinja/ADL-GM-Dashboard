source("scripts/export_war_room.R")
board <- jsonlite::read_json("docs/war-room/snapshot.json")
out <- tempfile()
board$clocks <- board$raw <- "excluded"
publish_war_board(board,out,board$season)
saved <- jsonlite::read_json(out)
stopifnot(is.null(saved$raw),is.null(saved$clocks),length(saved$teams)==32L)
before <- tools::md5sum(out)
board$errors <- list("future")
stopifnot(inherits(try(publish_war_board(board,out,board$season),silent=TRUE),"try-error"),
          identical(before,tools::md5sum(out)))
unlink(out)
