"""Constants for the Flashforge integration."""

DOMAIN = "flashforge"
DEFAULT_NAME = "FlashForge"
DEFAULT_PORT = 8899

CONF_SERIAL_NUMBER = "serial_number"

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
