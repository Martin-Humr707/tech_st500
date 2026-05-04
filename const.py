DOMAIN = "st480"

CONF_HOST = "host"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_SCAN_INTERVAL = "scan_interval"

CONF_OUTDOOR_TEMP_OFFSET = "outdoor_temp_offset"
DEFAULT_OUTDOOR_TEMP_OFFSET = 0.0

DEFAULT_SCAN_INTERVAL = 5  # seconds

# regex-based parser will extract key/value pairs from ANY payload form:
# - "500_2,501_690,..."
# - "826p1_65521826p2_0826p3_0" (concatenated)
PAIR_REGEX = r"(\d+(?:p\d+)?)_(-?\d+)"
