"""Constants for the Flashforge integration."""

DOMAIN = "flashforge"
DEFAULT_NAME = "FlashForge"
DEFAULT_PORT = 8899

CONF_SERIAL_NUMBER = "serial_number"
CONF_CHECK_CODE = "check_code"
CONF_PROTOCOL = "protocol"
CONF_MODEL = "model"

# Older printers use the TCP G-code protocol on port 8899. Newer printers
# (Adventurer 5M, 5M Pro, AD5X) also have an HTTP API on port 8898.
PROTOCOL_LEGACY = "legacy"
PROTOCOL_HTTP = "http"
HTTP_PORT = 8898

SCAN_INTERVAL = 30
# The file list rarely changes, so only fetch it every few minutes
# (or when the printer status changes) instead of on every update.
FILE_LIST_INTERVAL = 300
MAX_FAILED_UPDATES = 3

ATTR_FILE_NAME = "file_name"
CONF_PRINTER = "printer"

SERVICE_PAUSE = "pause"
SERVICE_CONTINUE_PRINT = "continue_print"
SERVICE_ABORT = "abort"
SERVICE_PRINT_FILE = "print_file"
SERVICE_GET_FILE_NAMES = "get_file_names"
