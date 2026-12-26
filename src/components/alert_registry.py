STATE_REGISTRY = {
    0: "normal",
    1: "warning",
    -1: "critical"
}

STATE_TO_ID = {v: k for k, v in STATE_REGISTRY.items()}

ALARM_FUNCTIONS = [
    "Alarm_Static_CPU",
    "Alarm_AI_Anomaly"
]