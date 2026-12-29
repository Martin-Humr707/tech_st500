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

# --- coal tracking ---
GT_FEEDER = "511"
GT_FUEL = "873"
FUEL_PERCENT_SHIFT = 9  # percent in the upper 7 bits, kilograms in the lower 9

# These are set in the controller's service menu and cannot be read from it.
CONF_COAL_SPAN = "coal_span_kg"  # coal between controller "full" and "empty"
CONF_COAL_RESERVE = "coal_reserve_kg"  # coal left when the controller says "empty"
CONF_BUCKET = "bucket_kg"
CONF_REFILL_LEAD = "refill_lead_hours"
DEFAULT_COAL_SPAN = 225.0
DEFAULT_COAL_RESERVE = 25.0
DEFAULT_BUCKET = 20.0
DEFAULT_REFILL_LEAD = 24.0

# --- control ---
CONF_ALLOW_WRITE = "allow_write"
CONF_ADMIN_USERNAME = "admin_username"
CONF_ADMIN_PASSWORD = "admin_password"

# The only registers that are ever written -> register with their limits
# (maximum in the high byte, minimum in the low byte)
WRITABLE = {"502": "790", "654": "791", "759p1": "827p1"}
