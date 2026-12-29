DOMAIN = "st480"

CONF_HOST = "host"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_SCAN_INTERVAL = "scan_interval"

CONF_OUTDOOR_TEMP_OFFSET = "outdoor_temp_offset"
DEFAULT_OUTDOOR_TEMP_OFFSET = 0.0

DEFAULT_SCAN_INTERVAL = 5  # seconds
MIN_SCAN_INTERVAL = 2  # seconds

# How long a register missing from responses keeps its last value
STALE_AFTER = 300  # seconds

# regex-based parser will extract key/value pairs from ANY payload form:
# - "500_2,501_690,..."
# - "826p1_65521826p2_0826p3_0" (concatenated)
# In the concatenated form a value ends where the next 3-digit register ("826p2_") starts.
PAIR_REGEX = r"(\d+(?:p\d+)?)_(-?\d+?)(?=\d{3}p\d+_|\D|$)"
