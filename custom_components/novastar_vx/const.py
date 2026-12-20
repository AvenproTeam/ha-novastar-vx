"""Constants for the NovaStar VX integration."""

DOMAIN = "novastar_vx"

DEFAULT_PORT = 5200
CONF_LAYOUT = "layout"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_TEMP_LIMIT = "temperature_limit"
CONF_CARD_ENTITIES = "card_entities"
CONF_CONTROL_INTERVAL = "control_interval"
CONF_REQUEST_GAP = "request_gap"  # milliseconds between requests
CONF_RESCAN = "rescan"
CONF_ALLOW_CONTROL = "allow_control"

DEFAULT_SCAN_INTERVAL = 60  # NovaLCT reads its monitoring data every 60 s
DEFAULT_CONTROL_INTERVAL = 15
MIN_CONTROL_INTERVAL = 2
DEFAULT_REQUEST_GAP = 100
MIN_REQUEST_GAP = 0
MAX_REQUEST_GAP = 1000
# Defaults before 1.6.0; entries still on them are moved to the calmer ones.
OLD_DEFAULT_SCAN_INTERVAL = 30
OLD_DEFAULT_CONTROL_INTERVAL = 5
MAX_CONTROL_INTERVAL = 60
DEFAULT_TEMP_LIMIT = 70
DEFAULT_CARD_ENTITIES = True
DEFAULT_ALLOW_CONTROL = False
# Bit error detection reads and clears every card's error counter now and then. Off by
# default: clearing a counter is a write to the receiving cards.
CONF_BIT_ERRORS = "bit_errors"
CONF_BIT_ERROR_INTERVAL = "bit_error_interval"  # minutes between two readings
DEFAULT_BIT_ERRORS = False
DEFAULT_BIT_ERROR_INTERVAL = 5
MIN_BIT_ERROR_INTERVAL = 1
MAX_BIT_ERROR_INTERVAL = 30
