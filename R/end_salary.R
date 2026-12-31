# One ADL year-end publication for the ranking tables and the underlying roster.
end_salary_snapshot <- function(year, path = sprintf("data/salary_snapshots/end%02d.json", year %% 100)) {
  if (!file.exists(path)) return(NULL)
  data <- jsonlite::read_json(path, simplifyVector = TRUE)
  source <- sprintf("End%02d Sal", year %% 100)
  r <- data$rosters
  curve <- data$curve
  positions <- c("QB","RB","WR","TE","PK/PN","PK","PN","DT","DE","LB","CB","S")
  stopifnot(data$season == year, identical(data$source, source),
            is.data.frame(r), is.data.frame(curve), length(unique(r$franchise_id)) == 32,
            !anyDuplicated(r[c("conference","player_id")]), all(is.finite(r$salary)), all(r$salary > 0),
            setequal(curve$position,positions), all(curve$salary_source == source),
            setequal(r$player_pos,setdiff(positions,"PK/PN")))
  for (p in positions) {
    block <- curve[curve$position == p,]
    salaries <- sort(r$salary[r$player_pos %in% strsplit(p,"/",fixed=TRUE)[[1]]],decreasing=TRUE)
    stopifnot(length(salaries) >= 4, all(is.finite(block$salary)),
              identical(as.integer(block$rank),seq.int(-1L,length(salaries))),
              identical(as.numeric(block$salary[block$rank > 0]),as.numeric(salaries)))
  }
  data
}
