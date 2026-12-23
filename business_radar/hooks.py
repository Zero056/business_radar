app_name = "business_radar"
app_title = "Business Radar"
app_publisher = "Hazem"
app_description = "Deterministic business monitoring, anomaly detection and decision support for Frappe and ERPNext"
app_email = "hazemsharaf56@gmail.com"
app_license = "MIT"

required_apps = ["frappe", "erpnext"]

# Bundles get a new file name on every change, so browsers never run a stale copy.
app_include_js = ["business_radar.bundle.js", "/assets/business_radar/js/logo_home.js?v=1"]
app_include_css = ["business_radar.bundle.css", "/api/method/business_radar.brand.css"]

# Record-level visibility. These only ever narrow what role permissions allow.
permission_query_conditions = {
    "Business Radar Alert": "business_radar.permissions.alert_query_conditions",
    "Business Radar Recommendation": "business_radar.permissions.recommendation_query_conditions",
    "Business Radar Health Snapshot": "business_radar.permissions.snapshot_query_conditions",
}
has_permission = {
    "Business Radar Alert": "business_radar.permissions.alert_has_permission",
    "Business Radar Recommendation": "business_radar.permissions.recommendation_has_permission",
    "Business Radar Health Snapshot": "business_radar.permissions.snapshot_has_permission",
}

# Roles must exist before DocType permissions are synced, hence before_install.
before_install = "business_radar.install.before_install"
after_install = "business_radar.install.after_install"
after_migrate = ["business_radar.install.after_migrate"]

# The dispatcher runs every 15 minutes and enqueues only rules that are due
# according to their configured frequency. Heavy work never runs in the scheduler.
scheduler_events = {
    "cron": {
        "*/15 * * * *": [
            "business_radar.monitoring.scheduler.dispatch_due_runs",
        ],
        "*/5 * * * *": [
            "business_radar.database.scanner.save_slow_queries",
        ],
    },
    "daily": [
        "business_radar.monitoring.retention.purge_expired_logs",
        "business_radar.database.scanner.daily",
    ],
}

# Slow query timing for the Database page. See business_radar/database/recorder.py.
before_request = ["business_radar.database.recorder.start"]
after_request = ["business_radar.database.recorder.finish"]
before_job = ["business_radar.database.recorder.start"]
after_job = ["business_radar.database.recorder.finish"]

# Logo chosen in Business Radar Settings.
doc_events = {"Business Radar Settings": {"validate": "business_radar.brand.check_logo_files"}}
