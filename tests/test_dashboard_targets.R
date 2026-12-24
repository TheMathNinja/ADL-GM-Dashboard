source("scripts/dashboard_targets.R")
test_targets <- function() {
  tmp <- tempfile()
  dir.create(tmp)
  old <- setwd(tmp)
  on.exit(setwd(old))
  Sys.setenv(SHINYAPPS_ACCOUNT="old", SHINYAPPS_TOKEN="a", SHINYAPPS_SECRET="b",
             POSIT_CLIENT_ID="test", POSIT_CLIENT_SECRET="test", POSIT_ACCOUNT="new",
             POSIT_EXT_CONTENT_ID="migrated-id", ADL_GITHUB_WORKFLOW_TOKEN="fake")
  login <- function(...) NULL
  calls <- character()
  publish <- function(...) {
    x <- list(...)
    calls <<- c(calls, x$server)
    path <- "secrets/github_workflow_token.txt"
    if (x$server == "connect.posit.cloud") {
      stopifnot(!file.exists(path), identical(x$appFiles, "app.R"),
                identical(x$appId, "migrated-id"), x$account == "new",
                identical(x$envVars, "ADL_GITHUB_WORKFLOW_TOKEN"))
    } else {
      stopifnot(x$account == "old", file.exists(path) == (mode != "stage"),
                (path %in% x$appFiles) == (mode != "stage"))
    }
    invisible(TRUE)
  }
  for (mode in c("shinyapps", "stage", "preview", "cloud")) {
    calls <- character()
    deploy_dashboard(mode, "app.R", publish, login, login)
    expected <- c(if (mode != "cloud") "shinyapps.io",
                  if (mode %in% c("preview", "cloud")) "connect.posit.cloud")
    stopifnot(identical(calls, expected), !file.exists("secrets/github_workflow_token.txt"))
  }
  calls <- character()
  # rsconnect can log a failed publish and return FALSE without throwing.
  for (mode in c("preview", "cloud")) {
    for (result in list(FALSE, NULL)) {
      calls <- character()
      reject <- function(...) {
        publish(...)
        if (list(...)$server == "connect.posit.cloud") return(invisible(result))
        invisible(TRUE)
      }
      failure <- try(deploy_dashboard(mode, "app.R", reject, login, login), silent=TRUE)
      stopifnot(inherits(failure, "try-error"),
                grepl("Posit Connect Cloud", failure),
                sum(calls == "connect.posit.cloud") == 1L,
                !file.exists("secrets/github_workflow_token.txt"))
    }
  }
  calls <- character()
  Sys.unsetenv("POSIT_EXT_CONTENT_ID")
  stopifnot(inherits(try(deploy_dashboard("cloud","app.R",publish,login,login), silent=TRUE),
                     "try-error"), !length(calls))
}
test_targets()
