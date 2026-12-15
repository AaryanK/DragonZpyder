"""Conservative structured spreadsheet formula admission.

Explicit literal cells remain literal. The structured authoring compiler admits
common local calculations but not external imports, network functions, dynamic
indirection, add-ons or arbitrary named functions. Raw provider operations
remain separately authorized and are not covered by this validation.
"""
import re

SAFE_FUNCTIONS=frozenset("SUM SUMIF SUMIFS AVERAGE AVERAGEIF AVERAGEIFS MIN MAX COUNT COUNTA COUNTIF COUNTIFS IF IFS IFERROR IFNA AND OR NOT ABS ROUND ROUNDUP ROUNDDOWN INT MOD POWER SQRT PRODUCT SUMPRODUCT MEDIAN STDEV STDEV.S STDEV.P VAR VAR.S VAR.P VLOOKUP HLOOKUP XLOOKUP INDEX MATCH XMATCH FILTER SORT SORTN UNIQUE ARRAYFORMULA CONCAT CONCATENATE TEXTJOIN LEFT RIGHT MID LEN TRIM LOWER UPPER EXACT SUBSTITUTE REPLACE TEXT VALUE DATE YEAR MONTH DAY EDATE EOMONTH DAYS NETWORKDAYS WORKDAY ISNUMBER ISTEXT ISBLANK ISERROR N PV FV PMT NPV IRR RATE NPER IPMT PPMT MIRR XIRR XNPV SLN DB DDB EFFECT NOMINAL CEILING FLOOR MROUND TRUNC SIGN EXP LN LOG LOG10 PI SIN COS TAN ASIN ACOS ATAN ATAN2 RADIANS DEGREES SUMSQ QUARTILE PERCENTILE RANK RANK.EQ LARGE SMALL CORREL COVARIANCE.P COVARIANCE.S SLOPE INTERCEPT RSQ FORECAST.LINEAR TREND COUNTBLANK AVERAGEA MAXIFS MINIFS SWITCH XOR TRUE FALSE SEQUENCE TRANSPOSE CHOOSE ROW ROWS COLUMN COLUMNS LOOKUP FIND SEARCH REPT CLEAN TODAY NOW WEEKDAY WEEKNUM ISOWEEKNUM YEARFRAC DATEVALUE TIME TIMEVALUE HOUR MINUTE SECOND DAYS360".split())
_QUOTED=re.compile(r'"(?:[^"]|"")*"|\'(?:[^\']|\'\')*\'')
_FUNCTION=re.compile(r"(?<![A-Za-z0-9_.])([A-Za-z_][A-Za-z0-9_.]*)\s*\(")

def validate_formula(value):
    if not isinstance(value,str) or not value.startswith("=") or not 2<=len(value)<=500 or any(ord(c)<32 for c in value):
        raise ValueError("Invalid structured spreadsheet formula")
    # Double quotes are literal data; single quotes identify sheet names.
    # Do not hide external workbook references inside quoted identifiers.
    def redact(match):
        token=match.group()
        if token.startswith("'"):
            name=token[1:-1].replace("''","'")
            if (not name or any(ch in name for ch in "[]|\\/:") or
                    value[match.end():match.end()+1]!="!"):
                raise ValueError("Unsafe quoted sheet reference")
            return "Sheet"
        return "0"
    stripped=_QUOTED.sub(redact,value)
    if re.search(r"#(?:REF!|DIV/0!|VALUE!|NAME\?|NUM!|NULL!|N/A)",stripped,re.I):
        raise ValueError("Pre-existing spreadsheet error literal")
    # Catch malformed nesting before any provider write. This is admission,
    # not a formula evaluator or a complete provider-specific grammar.
    stack=[]
    for ch in stripped:
        if ch in "({":
            stack.append(ch)
        elif ch in ")}":
            if not stack or stack.pop()!=("(", "{")[ch=="}"]:
                raise ValueError("Unbalanced spreadsheet formula")
    if stack:
        raise ValueError("Unbalanced spreadsheet formula")
    if any(c in stripped for c in ('"', "'", "[", "]", "|", "\\", "@", ":/")):
        raise ValueError("External or dynamic spreadsheet formula not supported")
    if any(name.upper() not in SAFE_FUNCTIONS for name in _FUNCTION.findall(stripped)):
        raise ValueError("Unapproved structured spreadsheet function")
    return value
