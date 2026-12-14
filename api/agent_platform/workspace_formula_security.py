"""Conservative structured spreadsheet formula admission.

Explicit literal cells remain literal. The structured authoring compiler admits
common local calculations but not external imports, network functions, dynamic
indirection, add-ons or arbitrary named functions. Raw provider operations
remain separately authorized and are not covered by this validation.
"""
import re

SAFE_FUNCTIONS=frozenset("SUM SUMIF SUMIFS AVERAGE AVERAGEIF AVERAGEIFS MIN MAX COUNT COUNTA COUNTIF COUNTIFS IF IFS IFERROR IFNA AND OR NOT ABS ROUND ROUNDUP ROUNDDOWN INT MOD POWER SQRT PRODUCT SUMPRODUCT MEDIAN STDEV STDEV.S STDEV.P VAR VAR.S VAR.P VLOOKUP HLOOKUP XLOOKUP INDEX MATCH XMATCH FILTER SORT SORTN UNIQUE ARRAYFORMULA CONCAT CONCATENATE TEXTJOIN LEFT RIGHT MID LEN TRIM LOWER UPPER EXACT SUBSTITUTE REPLACE TEXT VALUE DATE YEAR MONTH DAY EDATE EOMONTH DAYS NETWORKDAYS WORKDAY ISNUMBER ISTEXT ISBLANK ISERROR N PV FV PMT NPV IRR RATE".split())
_QUOTED=re.compile(r'"(?:[^"]|"")*"|\'(?:[^\']|\'\')*\'')
_FUNCTION=re.compile(r"(?<![A-Za-z0-9_.])([A-Za-z_][A-Za-z0-9_.]*)\s*\(")

def validate_formula(value):
    if not isinstance(value,str) or not value.startswith("=") or not 2<=len(value)<=500 or any(ord(c)<32 for c in value):
        raise ValueError("Invalid structured spreadsheet formula")
    stripped=_QUOTED.sub("",value)
    if any(c in stripped for c in ('"', "'", "[", "]", "|", "\\", "@", ":/")):
        raise ValueError("External or dynamic spreadsheet formula not supported")
    if any(name.upper() not in SAFE_FUNCTIONS for name in _FUNCTION.findall(stripped)):
        raise ValueError("Unapproved structured spreadsheet function")
    return value
