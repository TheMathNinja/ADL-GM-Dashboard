source("scripts/dashboard_targets.R")
for (target in c("shinyapps", "stage", "preview", "cloud")) {
  result <- tryCatch(deploy_dashboard(target, character()), error = conditionMessage)
  stopifnot(startsWith(result, "Hosted publishing retired."))
}
for (tool in c("comp", "ext", "cap", "war-room")) {
  stopifnot(file.exists(file.path("docs", tool, "index.html")))
}
cat("Hosted deployment disabled and Pages modules present.\n")
