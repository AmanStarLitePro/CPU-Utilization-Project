from pathlib import Path
from datetime import datetime
import os

from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
    Image, KeepTogether, ListFlowable, ListItem
)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon


PROJECT = Path(r"D:\IMP\git-cpu-utilization")
OUTPUT = PROJECT / "docs" / "CPU_Utilization_Project_Documentation.pdf"

NAVY = HexColor("#17324D")
BLUE = HexColor("#1F77B4")
LIGHT_BLUE = HexColor("#EAF3F8")
TEAL = HexColor("#2A9D8F")
GREEN = HexColor("#5B9A6F")
ORANGE = HexColor("#F4A261")
RED = HexColor("#C94C4C")
GRAY = HexColor("#5F6B76")
LIGHT_GRAY = HexColor("#F3F5F7")


styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="CoverTitle", parent=styles["Title"], fontName="Helvetica-Bold",
    fontSize=26, leading=32, textColor=NAVY, alignment=TA_CENTER, spaceAfter=16
))
styles.add(ParagraphStyle(
    name="CoverSubtitle", parent=styles["Normal"], fontName="Helvetica",
    fontSize=13, leading=18, textColor=GRAY, alignment=TA_CENTER
))
styles.add(ParagraphStyle(
    name="SectionTitle", parent=styles["Heading1"], fontName="Helvetica-Bold",
    fontSize=17, leading=21, textColor=NAVY, spaceBefore=10, spaceAfter=8,
    keepWithNext=True
))
styles.add(ParagraphStyle(
    name="SubTitle", parent=styles["Heading2"], fontName="Helvetica-Bold",
    fontSize=12.5, leading=16, textColor=BLUE, spaceBefore=8, spaceAfter=5,
    keepWithNext=True
))
styles.add(ParagraphStyle(
    name="BodyCustom", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=9.2, leading=13.2, textColor=HexColor("#263238"), spaceAfter=5
))
styles.add(ParagraphStyle(
    name="Small", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=8, leading=11, textColor=GRAY
))
styles.add(ParagraphStyle(
    name="CodeBlock", parent=styles["Code"], fontName="Courier", fontSize=7.2,
    leading=9.5, leftIndent=8, rightIndent=8, borderColor=HexColor("#CBD5DC"),
    borderWidth=0.5, borderPadding=6, backColor=HexColor("#F7F9FA"),
    spaceBefore=4, spaceAfter=7
))
styles.add(ParagraphStyle(
    name="Callout", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=9, leading=12.5, leftIndent=8, rightIndent=8,
    borderColor=TEAL, borderWidth=0.8, borderPadding=8,
    backColor=HexColor("#EDF7F5"), spaceBefore=5, spaceAfter=8
))


def para(text, style="BodyCustom"):
    return Paragraph(text, styles[style])


def bullets(items, level=0):
    return ListFlowable(
        [ListItem(para(item), leftIndent=12) for item in items],
        bulletType="bullet", start="circle", leftIndent=18 + level * 10,
        bulletFontName="Helvetica", bulletFontSize=6, spaceAfter=6
    )


def heading(text, level=1):
    return Paragraph(text, styles["SectionTitle" if level == 1 else "SubTitle"])


def table(headers, rows, widths=None):
    data = [[para(str(h), "Small") for h in headers]]
    for row in rows:
        data.append([para(str(v), "Small") if not hasattr(v, "wrap") else v for v in row])
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, HexColor("#C8D0D6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, HexColor("#F7F9FA")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def architecture_drawing():
    d = Drawing(500, 220)
    boxes = [
        (20, 155, 105, 45, "Telemetry", "psutil / 60 sec"),
        (155, 155, 105, 45, "Cassandra", "Raw + Alert tables"),
        (290, 155, 105, 45, "FastAPI", "REST endpoints"),
        (425, 155, 55, 45, "Client", "Charts / ITSM"),
        (155, 55, 105, 45, "Scheduler", "Every 1 minute"),
        (290, 55, 105, 45, "Orchestrator", "Rules + Prophet"),
        (425, 55, 55, 45, "Logs", "By level"),
    ]
    for x, y, w, h, title, subtitle in boxes:
        d.add(Rect(x, y, w, h, rx=6, ry=6, fillColor=LIGHT_BLUE, strokeColor=BLUE))
        d.add(String(x + 8, y + h - 17, title, fontName="Helvetica-Bold", fontSize=9, fillColor=NAVY))
        d.add(String(x + 8, y + 10, subtitle, fontName="Helvetica", fontSize=7, fillColor=GRAY))
    arrows = [((125, 177), (155, 177)), ((260, 177), (290, 177)),
              ((395, 177), (425, 177)), ((207, 100), (207, 155)),
              ((260, 77), (290, 77)), ((395, 77), (425, 77))]
    for (x1, y1), (x2, y2) in arrows:
        d.add(Line(x1, y1, x2, y2, strokeColor=TEAL, strokeWidth=2))
        ang = 0 if x2 >= x1 else 180
        d.add(Polygon([x2, y2, x2-7, y2+4, x2-7, y2-4], fillColor=TEAL))
    d.add(String(20, 20, "Runtime flow: ingest -> persist -> schedule/API evaluation -> hybrid alert -> query/acknowledge",
                 fontName="Helvetica-Bold", fontSize=8, fillColor=NAVY))
    return d


class DocTemplate(SimpleDocTemplate):
    pass


def header_footer(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setStrokeColor(HexColor("#D9E1E6"))
    canvas.line(doc.leftMargin, height - 14*mm, width - doc.rightMargin, height - 14*mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GRAY)
    canvas.drawString(doc.leftMargin, height - 11*mm, "CPU Utilization AI & Rule-Based Alert System")
    canvas.drawRightString(width - doc.rightMargin, height - 11*mm, "Project Documentation")
    canvas.line(doc.leftMargin, 13*mm, width - doc.rightMargin, 13*mm)
    canvas.drawString(doc.leftMargin, 9*mm, "Version 1.0")
    canvas.drawRightString(width - doc.rightMargin, 9*mm, f"Page {doc.page}")
    canvas.restoreState()


def afterFlowable(self, flowable):
    if isinstance(flowable, Paragraph):
        style = flowable.style.name
        if style in ("SectionTitle", "SubTitle"):
            level = 0 if style == "SectionTitle" else 1
            text = flowable.getPlainText()
            key = f"h{self.seq.nextf('heading')}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=False)
            self.notify("TOCEntry", (level, text, self.page, key))


DocTemplate.afterFlowable = afterFlowable


story = []

# Cover
story.append(Spacer(1, 42*mm))
story.append(Paragraph("CPU Utilization<br/>AI &amp; Rule-Based Alert System", styles["CoverTitle"]))
story.append(Spacer(1, 5*mm))
story.append(Paragraph("Comprehensive Technical and Operational Documentation", styles["CoverSubtitle"]))
story.append(Spacer(1, 12*mm))
story.append(table(
    ["Project Item", "Details"],
    [
        ("Project name", "cpu_utilization"),
        ("Package version", "1.0"),
        ("Python requirement", ">= 3.10"),
        ("Primary interfaces", "FastAPI REST API, APScheduler worker"),
        ("Data platform", "Apache Cassandra 5.0"),
        ("Forecasting engine", "Meta Prophet models by device"),
        ("Document generated", datetime.now().strftime("%Y-%m-%d %H:%M")),
    ],
    widths=[155, 320]
))
story.append(Spacer(1, 22*mm))
story.append(Paragraph(
    "Prepared from the repository implementation, configuration, notebooks, and generated artifacts.",
    styles["CoverSubtitle"]
))
story.append(PageBreak())

# TOC
story.append(heading("Table of Contents"))
toc = TableOfContents()
toc.levelStyles = [
    ParagraphStyle(name="TOC0", fontName="Helvetica-Bold", fontSize=10, leading=14,
                   textColor=NAVY, leftIndent=0, firstLineIndent=0, spaceBefore=3),
    ParagraphStyle(name="TOC1", fontName="Helvetica", fontSize=9, leading=12,
                   textColor=GRAY, leftIndent=16, firstLineIndent=0),
]
story.append(toc)
story.append(PageBreak())

story.append(heading("1. Executive Overview"))
story.append(para(
    "This project is an end-to-end CPU utilization monitoring and anomaly-alerting platform. "
    "A background worker collects local machine CPU percentage once per minute, stores telemetry in Cassandra, "
    "and a FastAPI service exposes data, configuration, alert testing, model training, historical alert, acknowledgement, "
    "and graph-analysis operations."
))
story.append(para(
    "The alert engine is hybrid: a configurable threshold-based CPU rule detects warning and critical streaks, "
    "while a trained Prophet forecast detects values outside device-specific prediction intervals. "
    "The orchestrator combines both engines, applies maintenance suppressions, preserves historical consecutive-hit context, "
    "and writes resolved records to service-specific Cassandra tables."
))
story.append(architecture_drawing())
story.append(heading("Key Capabilities", 2))
story.append(bullets([
    "One-minute local CPU telemetry collection with environment-driven identity and status fields.",
    "Raw telemetry retrieval with service, device, IP, service name/status, and date filters.",
    "Static CPU threshold rules with per-device overrides and consecutive-hit escalation.",
    "AI anomaly detection using separate Prophet models per device.",
    "Configurable maintenance mode and alert-window selection.",
    "Historical alert storage, latest-state lookup, count aggregation, trend enrichment, and acknowledgement.",
    "Graph correlation of CPU readings with baseline/anomaly records.",
    "Rotating level-specific logs and a persistent stale-processing guard."
]))

story.append(heading("2. Repository Map"))
story.append(table(
    ["Path", "Responsibility"],
    [
        ("README.md", "Setup, configuration, server startup, and utility endpoint overview."),
        ("src/api/server.py", "FastAPI application, lifespan telemetry worker, CORS, server startup."),
        ("src/api/routers/", "REST route definitions for data fetching and CPU/alert operations."),
        ("src/api/dependencies.py", "Thread-safe shared Cassandra session with a one-hour idle TTL."),
        ("src/components/", "Rules engine, alert orchestrator, data processing, anomaly functions, model trainer."),
        ("src/pipelines/", "Data preparation, Prophet training/prediction, and pipeline entry points."),
        ("src/utils/", "Cassandra access, configuration persistence, worker telemetry, feature toolkit."),
        ("scheduler.py", "Independent one-minute APScheduler cycle for direct alert evaluation."),
        ("docker-compose.yml", "Cassandra 5.0 container and persistent named volume."),
        ("artifacts/", "Generated plots, Prophet model state, and stale-processing state."),
        ("notebooks/", "Cleaning, feature engineering, research, model training, and supporting analysis."),
        ("log_info/", "DEBUG, INFO, WARNING, ERROR, and CRITICAL log files."),
    ],
    widths=[135, 340]
))

story.append(heading("3. Runtime Architecture"))
story.append(heading("3.1 Telemetry Ingestion", 2))
story.append(para(
    "The FastAPI lifespan starts <font name='Courier'>run_telemetry_loop</font> in a worker thread. "
    "The telemetry loop opens an independent Cassandra session, samples <font name='Courier'>psutil.cpu_percent(interval=1)</font>, "
    "and writes once every 60 seconds. It emits status JSON based on simple CPU bands:"
))
story.append(table(
    ["CPU band", "service_status"],
    [("< 50%", '{"cpu_usage":"Normal"}'), ("50% to < 80%", '{"cpu_usage":"Warning"}'), (">= 80%", '{"cpu_usage":"critical"}')]
))
story.append(para(
    "Each row stores service/device identity, protocol, UTC timestamp, client ID, IP, monitoring JSON, service name, and status. "
    "The table primary key is the composite partition key (service_id, device_id) plus timestamp."
))

story.append(heading("3.2 Shared API and Cassandra Session", 2))
story.append(para(
    "FastAPI dependencies maintain one shared Cassandra cluster/session under a lock. The session is reused and a reset timer "
    "shuts it down after one hour of inactivity. Production mode optionally supplies PlainTextAuthProvider credentials. "
    "The keyspace is created automatically with SimpleStrategy and replication factor 1."
))
story.append(heading("3.3 Alert Evaluation Cycle", 2))
story.append(bullets([
    "Fetch user/static and AI configuration for the target service/device.",
    "Retrieve recent raw telemetry and prior alert states.",
    "Prevent immediate stale-data reprocessing with the last-timestamp/repeat-count state file.",
    "Clean nested monitoring JSON and normalize into a tabular CPU DataFrame.",
    "Run static threshold and AI prediction engines.",
    "Preserve normal baseline records and omit normal readings already represented by an anomaly.",
    "Write alert/baseline records and return the inserted count plus offline device information."
]))

story.append(PageBreak())
story.append(heading("4. Alerting and Anomaly Detection"))
story.append(heading("4.1 Static CPU Rules", 2))
story.append(para(
    "The static engine compares CPU usage against <font name='Courier'>cpu_threshold</font> (default 90.0). "
    "It counts consecutive threshold breaches per device, starting from persisted history when available. "
    "Default escalation is warning after 2 hits and critical after 3 hits."
))
story.append(table(
    ["Severity code", "Severity label", "Meaning"],
    [(0, "normal", "Below threshold or not enough consecutive hits."),
     (1, "warning", "Default threshold: warning_hits consecutive breaches."),
     (-1, "critical", "Default threshold: critical_hits consecutive breaches.")]
))
story.append(heading("4.2 AI Anomaly Rules", 2))
story.append(para(
    "For each device, the training pipeline creates a Prophet model. Cross-validation tunes changepoint prior scale, "
    "seasonality prior scale, seasonality mode, and 95% interval width. Device-series with no variance receive fixed defaults."
))
story.append(table(
    ["Prophet parameter", "Grid or default"],
    [
        ("changepoint_prior_scale", "[0.01, 0.05, 0.1]"),
        ("seasonality_prior_scale", "[0.1, 1.0, 10.0]"),
        ("seasonality_mode", "additive or multiplicative"),
        ("interval_width", "0.95"),
        ("Low-variance fallback", "0.05 changepoint, 10.0 seasonality, additive"),
    ],
))
story.append(para(
    "Prediction intervals are clipped to the CPU range 0-100%. A reading above yhat_upper or below yhat_lower "
    "is marked critical (<font name='Courier'>-1</font>) for the AI alarm; otherwise it is normal."
))

story.append(heading("4.3 Hybrid Orchestration", 2))
story.append(table(
    ["Alarm", "Function", "Suppressible behavior"],
    [
        ("Alarm_Static_CPU", "check_cpu_threshold", "Maintenance list or maintenance_mode"),
        ("Alarm_AI_Anomaly", "Prophet prediction_pipeline", "Maintenance list or maintenance_mode"),
        ("System_Baseline", "Orchestrator-generated normal row", "Removed where an anomaly already exists at the same timestamp/device"),
    ],
))
story.append(para(
    "A configuration may limit evaluation by <font name='Courier'>last_n_minutes</font> or by explicit "
    "<font name='Courier'>from_date/to_date</font>. Per-device static overrides are supported under "
    "<font name='Courier'>device_overrides[device_id]</font>. Maintenance suppression disables a named alarm or all alarms marked maintenance."
))

story.append(heading("4.4 State and Stale Handling", 2))
story.append(bullets([
    "The state file tracks the latest processed timestamp and repeated stale count per service.",
    "If the same latest timestamp is seen twice or more, the evaluation is skipped.",
    "Historical alert context older than 30 minutes relative to fresh raw telemetry is reset.",
    "Offline devices are identified as devices present in historical state but absent from the current data window.",
]))

story.append(PageBreak())
story.append(heading("5. Data and Storage Model"))
story.append(heading("5.1 Raw Telemetry Table", 2))
story.append(table(
    ["Column", "Cassandra type", "Purpose"],
    [
        ("service_id", "text", "Service identifier"),
        ("device_id", "text", "Device/host identifier"),
        ("protocol", "text", "Collection protocol"),
        ("data_received_on", "timestamp", "UTC ingestion time"),
        ("client_id", "text", "Client/tenant association"),
        ("ip", "text", "Device IP"),
        ("monitoring_data", "text", "Nested JSON containing CPU metric"),
        ("service_name", "text", "Human-readable service"),
        ("service_status", "text", "JSON status band"),
    ],
))
story.append(para(
    "Primary key: <font name='Courier'>((service_id, device_id), data_received_on)</font>. "
    "Rows are clustered in descending timestamp order."
))

story.append(heading("5.2 Alert Table", 2))
story.append(para(
    "Each service receives a derived table named <font name='Courier'>alerts_{service_id_without_hyphens_lowercase}</font>. "
    "The dynamic table is created before first insert."
))
story.append(table(
    ["Column", "Cassandra type", "Purpose"],
    [
        ("timestamp", "timestamp", "Alert/baseline timestamp"),
        ("device_id", "text", "Affected device"),
        ("client_id", "text", "Client/tenant association"),
        ("service_id", "text", "Owning service"),
        ("cpu_usage", "double", "CPU percentage"),
        ("alarm_name", "text", "Static, AI, or baseline name"),
        ("severity", "text", "normal, warning, or critical"),
        ("acknowledged", "boolean", "Incident acknowledgement state"),
    ],
))
story.append(para(
    "Primary key: <font name='Courier'>((service_id, device_id), timestamp, alarm_name)</font>. "
    "Timestamp is descending and alarm_name is ascending in clustering order."
))

story.append(heading("5.3 Configuration Table", 2))
story.append(table(
    ["Column", "Cassandra type", "Purpose"],
    [
        ("service_id", "text", "Configuration owner"),
        ("device_id", "text", "Exact device or DEFAULT"),
        ("client_id", "text", "Optional client association"),
        ("updated_at", "timestamp", "Last update time"),
        ("static_cpu_alarm_config", "text", "JSON static-rule configuration"),
        ("ai_anomaly_alarm_config", "text", "JSON AI configuration"),
        ("maintenance_alarms", "list&lt;text&gt;", "Alarms placed in maintenance"),
    ],
))
story.append(para(
    "Primary key: <font name='Courier'>(service_id, device_id)</font>. "
    "Configuration is fetched dynamically and attached to alert responses."
))

story.append(heading("5.4 Monitoring JSON Shape", 2))
story.append(Paragraph(
    '{"result":{"Cpu usage":"{\\"cpu_usage\\":72.5,\\"units\\":{\\"cpu_usage\\":\\"%\\"}}"},'
    '"dryRunStatus":"Success"}',
    styles["CodeBlock"]
))

story.append(PageBreak())
story.append(heading("6. API Reference"))
story.append(table(
    ["Method", "Endpoint", "Purpose"],
    [
        ("GET", "/", "Health and pipeline-loaded state."),
        ("POST", "/fetch_data/", "Filtered historical raw Cassandra telemetry."),
        ("PUT", "/cpu_utilization/update_flags", "Acknowledge/resolve a continuous alarm streak."),
        ("POST", "/cpu_utilization/fetch_graph_analysis", "Correlated CPU and anomaly graph records."),
        ("POST", "/cpu_utilization/store_alerts", "Evaluate and persist alert/baseline records."),
        ("POST", "/cpu_utilization/fetch_historical_data", "Historical alert records with filters and limit."),
        ("POST", "/cpu_utilization/fetch_latest_alerts", "Latest unacknowledged state per device/alarm."),
        ("POST", "/cpu_utilization/count_latest_alerts", "Counts latest states by severity/alarm."),
        ("POST", "/cpu_utilization/test_alert", "Manually test alert logic without database storage."),
        ("POST", "/cpu_utilization/train_model", "Train/reload Prophet models for a date window."),
        ("POST", "/cpu_utilization/config/save", "Store/update user alert configuration."),
        ("POST", "/cpu_utilization/config/fetch", "Fetch configuration for service/device."),
    ],
    widths=[48, 205, 220]
))

story.append(heading("6.1 Core Request Examples", 2))
story.append(Paragraph(
    "POST /cpu_utilization/store_alerts", styles["SubTitle"]
))
story.append(Paragraph(
    '{\n  "service_id": "f9a8b7c6-d5e4-4321-9876-0a1b2c3d4e5f",\n'
    '  "device_id": "host-01",\n'
    '  "static_cpu_alarm_config": {"cpu_threshold": 90, "warning_hits": 2, "critical_hits": 3},\n'
    '  "ai_anomaly_alarm_config": {"last_n_minutes": 10},\n'
    '  "maintenance_alarms": []\n}',
    styles["CodeBlock"]
))
story.append(Paragraph(
    "POST /cpu_utilization/fetch_latest_alerts", styles["SubTitle"]
))
story.append(Paragraph(
    '{\n  "service_id": "f9a8b7c6-d5e4-4321-9876-0a1b2c3d4e5f",\n'
    '  "device_id": "host-01",\n'
    '  "severity": ["warning", "critical"],\n'
    '  "alarm_names": ["Alarm_Static_CPU", "Alarm_AI_Anomaly"],\n'
    '  "include_trends": true,\n'
    '  "limit": 1000\n}',
    styles["CodeBlock"]
))

story.append(heading("6.2 Response and Filtering Behavior", 2))
story.append(bullets([
    "Data limits default to 1000; fetch_historical_data slices the returned records to the requested limit.",
    "Latest-state queries remove acknowledged records and select the newest record per device/alarm.",
    "Trend output includes the last 30 minutes of matching CPU readings.",
    "Graph analysis merges multiple records per timestamp/device, preferring non-baseline anomaly records.",
    "Dynamic descriptions include current CPU usage and static threshold values.",
    "Errors are surfaced as HTTP 400/500/503 responses or FastAPI RuntimeError-derived 500 responses."
]))

story.append(PageBreak())
story.append(heading("7. Machine Learning Pipeline"))
story.append(heading("7.1 Data Preparation", 2))
story.append(bullets([
    "Monitoring data is parsed into metric_value, dryRunStatus, units, and status_severity.",
    "The primary metric is exposed as Cpu usage.",
    "Date values are normalized with pd.to_datetime; timezone offsets are removed for consistency.",
    "Training consumes data_received_on as ds and Cpu usage as y.",
    "Future/prediction frames are grouped by device_id.",
]))

story.append(heading("7.2 Training", 2))
story.append(para(
    "The training pipeline performs parameter-grid search per device. It resamples tuning data hourly, "
    "uses Prophet cross-validation with 10-day initial, 5-day period, and 1-day horizon, and selects the lowest mean RMSE."
))
story.append(table(
    ["Input", "Output"],
    [
        ("Raw historical Cassandra rows", "Cleaned CPU DataFrame"),
        ("Device-specific ds/y series", "One Prophet model per device"),
        ("Grid of Prophet parameters", "Device-specific best parameters"),
        ("All trained state", "joblib state at artifacts/generic_anomaly_model/prophet_model.joblib"),
        ("Loaded state", "Refreshed in-memory global orchestrator"),
    ],
))

story.append(heading("7.3 Prediction", 2))
story.append(para(
    "The prediction pipeline merges actual readings with yhat, yhat_lower, and yhat_upper for matching timestamp/device pairs. "
    "It marks actual readings outside the interval as anomalies. Device records with no matching trained model are skipped."
))

story.append(heading("7.4 Notebook Program", 2))
story.append(table(
    ["Notebook", "Likely role"],
    [
        ("data_cleaning_research.ipynb", "Cleaning strategy and source-data experiments."),
        ("feature_engineering.ipynb", "Feature creation and metric preparation."),
        ("model_training.ipynb", "Prophet/model training workflow."),
        ("research.ipynb", "Exploratory anomaly/research analysis."),
        ("ss.ipynb", "Supporting screenshots or experiment state."),
    ],
))

story.append(PageBreak())
story.append(heading("8. Scheduler and Background Operation"))
story.append(heading("8.1 Telemetry Worker", 2))
story.append(para(
    "The telemetry worker is created in the FastAPI lifespan and also can run independently under "
    "<font name='Courier'>python -m src.utils.worker</font>. It is a blocking loop that continuously writes data."
))
story.append(heading("8.2 Alert Scheduler", 2))
story.append(para(
    "<font name='Courier'>scheduler.py</font> uses APScheduler BlockingScheduler at a one-minute interval. "
    "At startup it immediately runs and then repeats. It obtains all configuration rows for the configured TARGET_SERVICE_ID "
    "(and optional TARGET_DEVICE_ID), evaluates each service/device, and calls save_data_to_cassandra directly."
))
story.append(Paragraph(
    "python scheduler.py",
    styles["CodeBlock"]
))
story.append(heading("8.3 Operational Coexistence", 2))
story.append(para(
    "When both the FastAPI worker and the independent scheduler run, they perform different functions: "
    "the worker ingests telemetry, while the scheduler evaluates alert cycles. "
    "Both share Cassandra and environment configuration but maintain separate sessions."
))

story.append(PageBreak())
story.append(heading("9. Deployment and Setup"))
story.append(heading("9.1 Prerequisites", 2))
story.append(bullets([
    "Python 3.10 or newer.",
    "uv package manager (optional setup tool but recommended in README).",
    "Cassandra reachable on localhost:9042 or configured host/port.",
    "Sufficient disk space for logs, plots, model state, and Cassandra volume.",
]))

story.append(heading("9.2 Installation", 2))
story.append(Paragraph(
    "uv venv -p 3.10\n"
    ".venv\\Scripts\\Activate.ps1\n"
    "uv pip install -r requirements.txt",
    styles["CodeBlock"]
))
story.append(heading("9.3 Cassandra Container", 2))
story.append(Paragraph(
    "docker compose up -d",
    styles["CodeBlock"]
))
story.append(para(
    "The compose file starts Cassandra 5.0 on port 9042 with cluster name cpu_prediction and persistent volume "
    "<font name='Courier'>cpu_prediction_volume</font>."
))

story.append(heading("9.4 Server Startup", 2))
story.append(table(
    ["Mode", "Command", "Behavior"],
    [
        ("Development", "python -m src.api.server", "Uvicorn reload mode"),
        ("Production", "python -m src.api.server --prod", "Multiple Uvicorn workers"),
        ("Environment production", "ENVIRONMENT=production python -m src.api.server", "Production branch inferred"),
        ("Independent telemetry", "python -m src.utils.worker", "Direct CPU sampling loop"),
    ],
))
story.append(para(
    "Default API port is 8000, with default worker count 2 in server.py. The README describes WORKERS default 4 for production, "
    "so deployment configuration should be verified against the launcher used."
))

story.append(heading("9.5 Environment Variables", 2))
story.append(table(
    ["Variable", "Used for"],
    [
        ("CASSANDRA_HOST", "Cassandra host list"),
        ("CASSANDRA_PORT", "Cassandra port"),
        ("CASSANDRA_KEYSPACE", "Raw, configuration, and alert keyspace"),
        ("TABLE_NAME", "Raw telemetry table"),
        ("CONFIG_TABLE_NAME", "Alert configuration table"),
        ("CASSANDRA_USERNAME/PASSWORD", "Production authentication"),
        ("SERVICE_ID, DEVICE_ID", "Telemetry identity"),
        ("CLIENT_ID, IP_ADDRESS, PROTOCOL", "Telemetry metadata"),
        ("SERVICE_NAME", "Telemetry service name"),
        ("PORT, WORKERS, ENVIRONMENT", "Server runtime"),
        ("IKON_BASE_URL, SOFTWARE_ID", "README utility integration variables"),
    ],
))

story.append(PageBreak())
story.append(heading("10. Configuration Examples"))
story.append(heading("10.1 Static Rule", 2))
story.append(Paragraph(
    '{\n  "cpu_threshold": 90.0,\n'
    '  "warning_hits": 2,\n'
    '  "critical_hits": 3,\n'
    '  "last_n_minutes": 10,\n'
    '  "device_overrides": {\n'
    '    "host-db-01": {"cpu_threshold": 85.0, "warning_hits": 1, "critical_hits": 2}\n'
    '  }\n}',
    styles["CodeBlock"]
))
story.append(heading("10.2 AI Rule", 2))
story.append(Paragraph(
    '{\n  "last_n_minutes": 45,\n'
    '  "maintenance_mode": false\n}',
    styles["CodeBlock"]
))
story.append(heading("10.3 Maintenance", 2))
story.append(Paragraph(
    '{\n  "maintenance_alarms": ["Alarm_AI_Anomaly"]\n}',
    styles["CodeBlock"]
))

story.append(heading("11. Logging and Observability"))
story.append(bullets([
    "Level-specific rotating files are stored under log_info/: debug.log, info.log, warning.log, error.log, and critical.log.",
    "ConcurrentRotatingFileHandler is used with 10 MB rotation and five backups.",
    "The logger also logs function context, timestamps, and exception stack traces where configured.",
    "Current operational output includes telemetry values, scheduler cycles, alert insert counts, model training progress, and stale/Cassandra errors.",
]))
story.append(para(
    "Recommended enhancements include structured JSON logs, correlation IDs, metrics export, database query timing, "
    "model quality metrics, health/readiness endpoints, and alert delivery/notification integration."
))

story.append(PageBreak())
story.append(heading("12. Generated Artifacts"))
story.append(table(
    ["Artifact area", "Description"],
    [
        ("artifacts/anomaly_plots/", "AI/anomaly plot images across many devices and timestamps."),
        ("artifacts/anomaly_plot/", "Alternate historical anomaly plots and model training plots."),
        ("artifacts/drift_plots/", "Drift-analysis plots for devices."),
        ("artifacts/generic_anomaly_model/", "Saved Prophet model state (joblib)."),
        ("artifacts/alert_state_tracking/", "Last timestamp/repeat count per service."),
    ],
))

# Representative images
anomaly_dir = PROJECT / "artifacts" / "anomaly_plots"
drift_dir = PROJECT / "artifacts" / "drift_plots"
old_plot_dir = PROJECT / "artifacts" / "anomaly_plot"

def image_if_exists(path, max_width=460, max_height=260):
    if not path.exists():
        return None
    img = Image(str(path))
    scale = min(max_width / img.drawWidth, max_height / img.drawHeight)
    img.drawWidth = img.drawWidth * scale
    img.drawHeight = img.drawHeight * scale
    return img

story.append(heading("Representative Visualizations", 2))
selected = []
if anomaly_dir.exists():
    selected += sorted(anomaly_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[:2]
if drift_dir.exists():
    selected += sorted(drift_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[:1]
if len(selected) < 3 and old_plot_dir.exists():
    selected += sorted(old_plot_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[:3-len(selected)]

for img_path in selected:
    img = image_if_exists(img_path)
    if img:
        story.append(KeepTogether([
            para(img_path.relative_to(PROJECT).as_posix(), "Small"),
            img,
            Spacer(1, 5)
        ]))

story.append(PageBreak())
story.append(heading("13. Security and Reliability Considerations"))
story.append(heading("13.1 Current Strengths", 2))
story.append(bullets([
    "Optional Cassandra authentication in production.",
    "CORS middleware currently configured for broad development access.",
    "Use of Cassandra prepared statements for inserts and updates.",
    "Configuration-based maintenance suppression.",
    "Stale and historical-state protection for alert continuity.",
]))

story.append(heading("13.2 Important Implementation Risks", 2))
story.append(table(
    ["Area", "Observation", "Recommendation"],
    [
        ("CORS", "allow_origins=[\"*\"] with credentials enabled.", "Restrict origins and validate frontend deployment."),
        ("Cassandra production", "Keyspace uses SimpleStrategy and RF=1.", "Use NetworkTopologyStrategy and adequate replication."),
        ("Dependencies", "setup.py pins Prophet 1.5.0 while requirements pins Prophet 1.2.0.", "Standardize the supported Prophet version."),
        ("Worker telemetry", "Hard-coded 127.0.0.1 in worker.", "Reuse host/port/configuration dependency."),
        ("Training artifacts", "Model state is loaded at module startup.", "Provide graceful fallback for missing/corrupt model."),
        ("CQL filtering", "ALLOW FILTERING is used extensively.", "Use partition-aware schemas and indexed query design."),
        ("Acknowledgement update", "Streak traversal logic should be validated against ordering.", "Add focused database integration tests."),
        ("Mutable defaults", "Several Pydantic lists/dicts use runtime mutable defaults.", "Prefer default_factory consistently."),
        ("Error handling", "Some paths catch and return empty/success-like responses.", "Define explicit retry/degraded/error semantics."),
        ("Security", "No API authentication/authorization is visible.", "Add auth, tenant scoping, and secret management."),
        ("Telemetry status", "Warning case uses mixed-case while filters use lowercase variants.", "Standardize status and severity enums."),
    ],
))

story.append(heading("14. Testing and Validation Strategy"))
story.append(para(
    "The repository does not visibly contain a dedicated pytest/unittest suite. Recommended validation should be organized "
    "around pure rule functions, data transformation, API contracts, Cassandra integration, and model behavior."
))
story.append(table(
    ["Test area", "Minimum coverage"],
    [
        ("Data pipeline", "Nested JSON parsing, missing fields, timezone normalization, duplicate aggregation."),
        ("Static rules", "Threshold boundary, warning/critical hits, reset behavior, device override."),
        ("AI detection", "Above/below interval, clipped bounds, missing models, empty data."),
        ("Orchestrator", "Maintenance mode, date window, baseline suppression, offline devices."),
        ("Cassandra", "Table creation, insert, latest-state query, acknowledgement streak, stale state."),
        ("API", "Valid/invalid Pydantic payloads, 400/500/503 responses, session lifecycle."),
        ("Training", "Low-variance series, grid tuning, save/load, model refresh."),
        ("Scheduler", "Immediate and interval runs, missing config, zero records."),
        ("Worker", "CPU band mapping, 60-second cadence, shutdown behavior."),
    ],
))

story.append(heading("15. Performance and Scaling"))
story.append(bullets([
    "Telemetry ingest and alert evaluation are simple but polling at one-minute intervals limits throughput.",
    "Parallel Cassandra inserts use concurrency 50 for alert batches.",
    "Prophet hyperparameter tuning is parallelized across parameter combinations at each device.",
    "Training should be scheduled rather than used as an endpoint under high request concurrency.",
    "Large device sets, CQL ALLOW FILTERING queries, and repeated Cassandra rows need partition-aware query design.",
    "Production Uvicorn workers and the shared session implementation require careful process/thread semantics.",
]))

story.append(heading("16. Operational Runbook"))
story.append(heading("Startup", 2))
story.append(bullets([
    "Verify or start Cassandra container.",
    "Configure environment variables and keyspace names.",
    "Install Python dependencies.",
    "Start FastAPI server.",
    "Verify GET / returns status ok.",
    "Train or verify the Prophet model artifact.",
    "Start scheduler if direct alert evaluation is required.",
]))
story.append(heading("Monitoring", 2))
story.append(bullets([
    "Watch error.log and warning.log during startup and database operations.",
    "Track raw table growth and data_received_on freshness.",
    "Check alert table row growth and acknowledgement usage.",
    "Verify model artifact timestamps after training.",
    "Confirm stale repeat count remains at zero for active services.",
]))
story.append(heading("Recovery", 2))
story.append(bullets([
    "Restart FastAPI to recreate Cassandra session and telemetry worker.",
    "Recreate keyspace/table automatically if missing.",
    "Retrain the model if Prophet state is absent or invalid.",
    "Reset stale state only when the service is intentionally restarted or duplicate timestamps must be reprocessed.",
    "Use the test_alert endpoint to isolate rule logic from database failures.",
]))

story.append(PageBreak())
story.append(heading("17. Known Mismatches and Maintenance Notes"))
story.append(table(
    ["Item", "Documented/implemented value"],
    [
        ("Prophet dependency", "setup.py: 1.5.0; requirements.txt and egg-info: 1.2.0"),
        ("Server worker default", "server.py: 2; README: 4 for production"),
        ("README prerequisites", "uv venv -p 3.10; text says Python 3.11 in one introductory line"),
        ("Threshold default", "Rules engine 90.0; dynamic description fallback 85.0"),
        ("Severity model", "Static rule uses -1/0/1 internal codes; persisted text is normal/warning/critical"),
        ("AI severity", "AI anomaly is internally critical; graph and latest state use persisted critical"),
        ("Monitoring status", "Warning is capitalized in worker JSON in one place"),
        ("Documentation scope", "README documents only utility fetch and server setup; implementation has broader alert APIs"),
    ],
))
story.append(para(
    "These differences should be reconciled in code/configuration before a formal production release."
))

story.append(heading("18. End-to-End Example"))
story.append(bullets([
    "FastAPI lifespan starts telemetry ingestion.",
    "Worker writes raw CPU at 60-second intervals.",
    "Scheduler or store_alerts API retrieves the relevant last-window rows.",
    "Data pipeline parses CPU usage and normalizes timestamps.",
    "Static rule computes consecutive breach state.",
    "Prophet model predicts a device-specific interval.",
    "Orchestrator merges static and AI alarms and adds baseline rows.",
    "Dynamic alert table is updated concurrently.",
    "Frontend fetches latest states, trend, configuration, and dynamic descriptions.",
    "User acknowledges an active alarm, updating the continuous streak.",
]))

story.append(heading("19. Conclusion"))
story.append(para(
    "The project provides a practical hybrid CPU observability system combining deterministic threshold rules and "
    "device-specific forecasting. Its strongest foundations are a clear separation of API, pipeline, orchestration, "
    "Cassandra storage, scheduling, and generated diagnostics. Production readiness will benefit most from dependency "
    "normalization, authentication, partition-aware data modeling, stronger tests, and explicit release-grade configuration."
))

doc = DocTemplate(
    str(OUTPUT),
    pagesize=A4,
    rightMargin=18*mm,
    leftMargin=18*mm,
    topMargin=18*mm,
    bottomMargin=18*mm,
    title="CPU Utilization AI & Rule-Based Alert System - Project Documentation",
    author="Aman Kumar Srivastav",
    subject="Technical and operational documentation",
)
doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
print(str(OUTPUT))
