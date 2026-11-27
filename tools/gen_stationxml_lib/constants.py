"""Constants for FDSN StationXML output."""

NS = "http://www.fdsn.org/xml/station/1"
SCHEMA_VERSION = "1.2"
MODULE = "gen_stationxml.py"
SOURCE = "onavi-anyshake-bridge"
SENSOR_DESCRIPTION = "ONAVI-B 3-axis accelerometer"
INPUT_UNITS = "m/s**2"
OUTPUT_UNITS = "count"
PZ_TRANSFER_FUNCTION = "LAPLACE (RADIANS/SECOND)"
#: The response is flat in acceleration at DC; all gains are defined there.
REFERENCE_FREQUENCY_HZ = 0.0
