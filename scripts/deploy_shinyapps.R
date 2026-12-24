if (!requireNamespace("rsconnect", quietly = TRUE)) {
  stop("Install rsconnect first: install.packages('rsconnect')", call. = FALSE)
}

options(repos = c(
  ffverse = "https://ffverse.r-universe.dev",
  CRAN = "https://cloud.r-project.org"
))

target <- Sys.getenv("ADL_DEPLOY_TARGET", "")
if (!nzchar(target)) target <- "shinyapps"
stopifnot(target %in% c("shinyapps", "stage", "preview", "cloud"))

# Connect Cloud reinstalls the exact package version in the manifest. The
# runner cache can outlive a development build removed from R-universe.
if (target %in% c("preview", "cloud")) {
  repo <- getOption("repos")[["ffverse"]]
  published <- available.packages(repos = repo, type = "source")
  if (!"ffscrapr" %in% rownames(published)) stop("Cannot verify the published ffscrapr source.")
  version <- published["ffscrapr", "Version"]
  if (packageVersion("ffscrapr") != version) {
    message("Refreshing ffscrapr from R-universe for Connect Cloud: ", version)
    install.packages("ffscrapr", repos = repo, type = "source", dependencies = FALSE)
    stopifnot(packageVersion("ffscrapr") == version)
  }
}

source("scripts/prepare_cap_manager.R", local = new.env(parent = globalenv()))
source("R/ext_deploy_guard.R")
assert_ext_deployable()

app_files <- c(
  "app.R",
  "DESCRIPTION",
  "config/nfl_teams.json",
  list.files("R", full.names = TRUE, recursive = TRUE),
  list.files("scripts", full.names = TRUE, recursive = TRUE),
  "data/comp_picks.rds",
  list.files("docs/war-room", full.names = TRUE),
  "docs/assets/gm-menu.css", "docs/assets/gm-menu.js",
  "docs/assets/gm-module-header.css", "docs/assets/gm-module-header.js",
  "docs/playoff-picture/index.html",
  "data/current_rosters.csv",
  "data/cap_manager.json",
  "data/cap_projection_rules.json",
  list.files("data",pattern="^tag_roster_weeks_[0-9]{4}[.]csv$",full.names=TRUE),
  list.files("docs/assets", pattern = "^nfl-player-jerseys-[0-9]{4}[.]json$", full.names = TRUE),
  "data/nfl-player-photo-urls.json",
  "data/ext_candidates.csv",
  "data/ext_free_agents.csv",
  "data/ext_pr_summary.csv",
  "data/pr_history.csv",
  "data/pr_player_identity.csv",
  "data/pr_weekly_snapshots.csv",
  list.files("data", pattern = "^nfl_schedule_[0-9]{4}[.]csv$", full.names = TRUE),
  file.path("data", paste0("ext_roster_weekly_snapshots_", Sys.getenv("CURRENT_SEASON", unset = format(Sys.Date(), "%Y")), ".csv")),
  "data/roster_metadata.csv",
  "data/score_metadata.csv",
  list.files("data", pattern = "^score_thursdays_[0-9]{4}[.]txt$", full.names = TRUE),
  "data/tag_accrual_history.csv",
  "data/ext_score_publication.rds",
  "data/salary_curves.csv",
  "data/salary_snapshots/ff_rosters_ADL25_2025_amended.csv",
  "data/salary_snapshots/ff_rosters_ADL25_2025_amended.rds",
  list.files("www", full.names = TRUE, recursive = TRUE)
)

source("scripts/dashboard_targets.R")
deploy_dashboard(target, app_files)
