# Stage publishes a token-free source for Posit's migration tool.
# Preview publishes production first so a Cloud failure cannot block the live update.
deploy_dashboard <- function(target, files, publish = rsconnect::deployApp,
                             legacy_login = rsconnect::setAccountInfo,
                             cloud_login = rsconnect::connectCloudClientCredentials) {
  required <- function(key) {
    value <- Sys.getenv(key)
    if (!nzchar(trimws(value))) stop("Missing ", key, call. = FALSE)
    value
  }
  stopifnot(target %in% c("shinyapps", "stage", "preview", "cloud"),
            !any(grepl("(^|/)secrets/|github_workflow_token[.]txt$", files)))
  token <- Sys.getenv("ADL_GITHUB_WORKFLOW_TOKEN")
  if (target != "cloud") {
    account <- required("SHINYAPPS_ACCOUNT")
    legacy_login(name = account, token = required("SHINYAPPS_TOKEN"),
                 secret = required("SHINYAPPS_SECRET"))
    legacy_files <- files
    if (target != "stage" && nzchar(token)) {
      path <- "secrets/github_workflow_token.txt"
      if (file.exists(path)) stop("Refusing to overwrite an existing credential file")
      dir.create(dirname(path), showWarnings = FALSE, mode = "0700")
      on.exit(unlink(path), add = TRUE)
      writeLines(token, path)
      legacy_files <- c(files, path)
    }
    publish(appDir = ".", appName = Sys.getenv("SHINYAPPS_APP_NAME", "adl-ext-calculator"),
            server = "shinyapps.io", account = account, appTitle = "ADL GM Dashboard",
            forceUpdate = TRUE, appFiles = legacy_files)
    if (length(legacy_files) > length(files)) unlink(path)
  }
  if (target %in% c("preview", "cloud")) {
    id <- required("POSIT_EXT_CONTENT_ID")
    account <- required("POSIT_ACCOUNT")
    if (!grepl("^[A-Za-z0-9_-]+$", id) || id == "17375209") stop("Invalid Cloud content ID")
    if (!nzchar(token)) stop("Missing manual refresh credential")
    cloud_login(clientId = required("POSIT_CLIENT_ID"),
                clientSecret = required("POSIT_CLIENT_SECRET"), accountName = account)
    published <- publish(appDir = ".", server = "connect.posit.cloud", account = account,
            appId = id, appFiles = files, envVars = "ADL_GITHUB_WORKFLOW_TOKEN",
            forceUpdate = TRUE, launch.browser = FALSE)
    if (!isTRUE(published)) {
      stop("Posit Connect Cloud did not confirm dashboard publication. Check the publishing log.", call. = FALSE)
    }
  }
}
