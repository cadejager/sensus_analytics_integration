"""Constants for the Sensus Analytics integration."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "sensus_analytics"
DEFAULT_NAME = "Sensus Analytics"
ATTRIBUTION = "Data provided by Sensus Analytics"

PARALLEL_UPDATES = 1

CONF_BASE_URL = "base_url"
CONF_COMMODITY = "commodity"
CONF_ACCOUNT_NUMBER = "account_number"
CONF_METER_NUMBER = "meter_number"
CONF_UNIT_TYPE = "unit_type"
CONF_TIER1_GALLONS = "tier1_gallons"
CONF_TIER1_PRICE = "tier1_price"
CONF_TIER2_GALLONS = "tier2_gallons"
CONF_TIER2_PRICE = "tier2_price"
CONF_TIER3_PRICE = "tier3_price"
CONF_SERVICE_FEE = "service_fee"
CONF_BILLING_DAY = "billing_day"
CONF_GAS_PRICE = "gas_price"
CONF_TOD_HIGH_PRICE = "tod_high_price"
CONF_TOD_HIGH_START = "tod_high_start"
CONF_TOD_HIGH_END = "tod_high_end"
CONF_TOD_MID_PRICE = "tod_mid_price"
CONF_TOD_MID_START = "tod_mid_start"
CONF_TOD_MID_END = "tod_mid_end"
CONF_TOD_LOW_PRICE = "tod_low_price"
CONF_TOD_WEEKENDS_LOW = "tod_weekends_low"
CONF_UPDATE_INTERVAL_MINUTES = "update_interval_minutes"

DEFAULT_UNIT_TYPE = "CCF"
DEFAULT_UPDATE_INTERVAL_MINUTES = 5
DEFAULT_BILLING_DAY = 1

UNIT_CCF = "CCF"
UNIT_GALLONS = "gal"
UNIT_KWH = "kWh"

COMMODITY_WATER = "water"
COMMODITY_ELECTRIC = "electric"
COMMODITY_GAS = "gas"
COMMODITIES = (COMMODITY_WATER, COMMODITY_ELECTRIC, COMMODITY_GAS)

# The integration that publishes Los Alamos County tariffs, and its action
RATES_DOMAIN = "losalamos_utility_rates"
RATES_SERVICE_GET_TARIFFS = "get_tariffs"

SERVICE_RELOAD_DATA = "reload_data"
SERVICE_IMPORT_HISTORY = "import_history"

ATTR_START_DATE = "start_date"
# How far back the import_history action may start
HISTORY_IMPORT_MAX_YEARS = 3
