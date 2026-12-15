if (!requireNamespace("rsconnect", quietly = TRUE)) {
  stop("Install rsconnect first: install.packages('rsconnect')", call. = FALSE)
}

options(repos = c(
  ffverse = "https://ffverse.r-universe.dev",
  CRAN = "https://cloud.r-project.org"
))

account <- Sys.getenv("SHINYAPPS_ACCOUNT", unset = "")
token <- Sys.getenv("SHINYAPPS_TOKEN", unset = "")
secret <- Sys.getenv("SHINYAPPS_SECRET", unset = "")
app_name <- Sys.getenv("SHINYAPPS_APP_NAME", unset = "adl-ext-calculator")

if (!nzchar(account) || !nzchar(token) || !nzchar(secret)) {
  stop(
    "Missing shinyapps.io credentials. Set SHINYAPPS_ACCOUNT, SHINYAPPS_TOKEN, ",
    "and SHINYAPPS_SECRET before deploying.",
    call. = FALSE
  )
}

source("scripts/prepare_cap_manager.R", local = new.env(parent = globalenv()))
source("R/ext_deploy_guard.R")
assert_ext_deployable()

rsconnect::setAccountInfo(
  name = account,
  token = token,
  secret = secret
)

github_workflow_token <- Sys.getenv("ADL_GITHUB_WORKFLOW_TOKEN", unset = "")
if (nzchar(github_workflow_token)) {
  dir.create("secrets", showWarnings = FALSE, recursive = TRUE)
  writeLines(github_workflow_token, file.path("secrets", "github_workflow_token.txt"))
}

app_files <- c(
  "app.R",
  "DESCRIPTION",
  "config/nfl_teams.json",
  list.files("R", full.names = TRUE, recursive = TRUE),
  list.files("scripts", full.names = TRUE, recursive = TRUE),
  "data/comp_picks.rds",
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

if (file.exists(file.path("secrets", "github_workflow_token.txt"))) {
  app_files <- c(app_files, file.path("secrets", "github_workflow_token.txt"))
}

rsconnect::deployApp(
  appDir = ".",
  appName = app_name,
  appTitle = "ADL GM Dashboard",
  forceUpdate = TRUE,
  appFiles = app_files
)
