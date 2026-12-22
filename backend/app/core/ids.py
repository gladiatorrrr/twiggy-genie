"""Dish and restaurant ids as people and models type them: r49, R0049 and R49 all mean R049.

The dataset's ids are a letter and a fixed number of digits (R001 to R120, D0001 to D3000).
Lookups accept any case, spaces around the id and any number of leading zeros; replies always use
the strict form from the database. Text that is not a letter and digits is returned as typed, so
it is simply not found.
"""

import re

_ID = re.compile(r"^\s*([A-Za-z])\s*0*(\d+)\s*$")
WIDTH = {"R": 3, "D": 4}


def normalize_id(value: str, prefix: str) -> str:
    match = _ID.match(value)
    if not match or match[1].upper() != prefix:
        return value.strip().upper()
    return f"{prefix}{int(match[2]):0{WIDTH[prefix]}d}"


def restaurant_id(value: str) -> str:
    return normalize_id(value, "R")


def dish_id(value: str) -> str:
    return normalize_id(value, "D")
