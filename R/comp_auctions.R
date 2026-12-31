# Join the winning auction to the last price change in its own conference.
# Export only franchise IDs. Bid comments and other transaction text stay local.
comp_auction_details <- function(comp, transactions) {
  teams <- comp$teams
  events <- comp$events
  wins <- events[events$cfa_event == "GAINED" & events$acquired == "auction", ]
  tx <- as.data.frame(transactions)
  keep <- tx$type %in% c("AUCTION_INIT", "AUCTION_BID", "AUCTION_WON") &
    as.numeric(tx$timestamp) >= as.numeric(comp$ufa_window$start) &
    as.numeric(tx$timestamp) < as.numeric(comp$ufa_window$end)
  tx <- tx[which(keep), ]
  tx <- tx[order(tx$timestamp, decreasing = TRUE), ]
  tx$conference <- teams$conference[match(tx$franchise_id, teams$franchise_id)]
  details <- list()
  for (i in seq_len(nrow(wins))) {
    win <- wins[i, ]
    bids <- tx[which(tx$conference == win$conference & tx$player_id == win$player_id), ]
    won <- which(bids$type == "AUCTION_WON" & bids$franchise_id == win$franchise_id &
                 bids$bid_amount == win$win_bid)
    if (length(won) != 1L || won == nrow(bids)) next
    bids <- bids[seq.int(won + 1L, nrow(bids)), ]
    if (bids$type[1] == "AUCTION_WON" || !isTRUE(bids$bid_amount[1] == win$win_bid) ||
        !isTRUE(bids$franchise_id[1] == win$franchise_id)) next
    start <- match("AUCTION_INIT", bids$type)
    if (is.na(start)) next
    bids <- bids[seq_len(start), ]
    if (any(bids$type == "AUCTION_WON")) next
    # MFL credits a proxy increase to the high bidder and names the challenger
    # in its generated comment. A direct win displaces the previous high bidder.
    forced <- NA_character_
    note <- bids$comments[1]
    if (length(note) && !is.na(note) && endsWith(note, " forced bid increase")) {
      name <- sub(" forced bid increase$", "", note)
      id <- teams$franchise_id[teams$conference == win$conference & teams$franchise_name == name]
      if (length(id) != 1L || id == win$franchise_id) next
      forced <- id
    }
    rival <- if (!is.na(forced)) forced else bids$franchise_id[which(bids$franchise_id != win$franchise_id)[1]]
    details[[length(details) + 1L]] <- list(player = win$player_id, winner = win$franchise_id,
      forced = forced, competitor = rival, nominated = bids$franchise_id[start])
  }
  list(built = comp$built_at, auctions = details)
}
