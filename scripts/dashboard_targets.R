# Compatibility guard for archived scripts. No network or credential access.
deploy_dashboard <- function(...) {
  stop("Hosted publishing retired. Use the verified GitHub Pages workflows.", call. = FALSE)
}
