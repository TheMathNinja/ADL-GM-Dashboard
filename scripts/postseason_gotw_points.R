write_adl_postseason_gotw_points <- function(regular, history, season, through_week,
                                            path="data/postseason_gotw_points.csv") {
  stopifnot(through_week %in% 12:16, nrow(regular) == 32L,
            !anyDuplicated(regular$franchise_id), all(is.finite(regular$potential_points)))
  # Preserve the last Playoff Picture potential-points fit for postseason scoring.
  past <- history[history$season < season,]
  early <- past[past$week == 11L, c("season","franchise_id","potential_points")]
  last <- past[past$week == 12L, c("season","franchise_id","points_for_week")]
  training <- merge(early, last, by=c("season","franchise_id"))
  stopifnot(nrow(training) >= 32L, !anyDuplicated(training[c("season","franchise_id")]))
  training$avg_pot <- training$potential_points/11
  model <- lm(points_for_week ~ avg_pot, training)
  mu <- pmax(0, predict(model, data.frame(avg_pot=regular$potential_points/12)))
  stopifnot(all(is.finite(mu)))
  readr::write_csv(data.frame(season=season, through_week=through_week, target_week=through_week+1L,
    franchise_id=sprintf("%04d", as.integer(regular$franchise_id)), projected_points=mu,
    model="ADL Playoff Picture potential-points fit"), path)
}
