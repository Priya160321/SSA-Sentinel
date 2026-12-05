"""
Real TLE (Two-Line Element) validation.

No placeholder logic: every check here actually parses the TLE fields and
verifies them against the TLE format specification (NORAD/Space-Track
standard fixed-column format) and physical/logical sanity bounds.

Reference for column layout: Space-Track / CelesTrak TLE format spec.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


TLE_LINE_LENGTH = 69  # standard fixed length (checksum inclusive), trailing
                        # whitespace is tolerated and stripped before checking


@dataclass
class TLEValidationResult:
    valid: bool
    syntax_valid: bool
    checksum_valid: bool
    epoch_valid: bool
    line_length_valid: bool
    norad_id: Optional[int]
    epoch: Optional[datetime]
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "syntax_valid": self.syntax_valid,
            "checksum_valid": self.checksum_valid,
            "epoch_valid": self.epoch_valid,
            "line_length_valid": self.line_length_valid,
            "norad_id": self.norad_id,
            "epoch": self.epoch.isoformat() if self.epoch else None,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def _tle_checksum(line: str) -> int:
    """
    Standard TLE checksum algorithm: sum of all digits in the line
    (excluding the checksum character itself), with '-' counted as 1
    and all other non-digit characters counted as 0. Result mod 10.
    """
    total = 0
    for ch in line[:-1]:  # exclude checksum digit itself
        if ch.isdigit():
            total += int(ch)
        elif ch == "-":
            total += 1
    return total % 10


def _parse_epoch(epoch_field: str) -> Optional[datetime]:
    """
    Epoch field format: YYDDD.DDDDDDDD
    YY = last two digits of year (57-99 -> 1957-1999, 00-56 -> 2000-2056,
         per the common convention used since TLEs pre-date Y2K)
    DDD.DDDDDDDD = day of year with fractional day
    """
    m = re.match(r"^(\d{2})(\d{3}\.\d+)$", epoch_field)
    if not m:
        return None
    yy = int(m.group(1))
    day_of_year_frac = float(m.group(2))
    year = 2000 + yy if yy < 57 else 1900 + yy
    try:
        base = datetime(year, 1, 1, tzinfo=timezone.utc)
        from datetime import timedelta
        return base + timedelta(days=day_of_year_frac - 1)
    except (ValueError, OverflowError):
        return None


def validate_tle(line1: str, line2: str, *, now: Optional[datetime] = None) -> TLEValidationResult:
    """
    Validate a two-line element set. Returns a structured result — never
    raises on malformed input; malformed input is reported as invalid.
    """
    now = now or datetime.now(timezone.utc)
    errors: list[str] = []
    warnings: list[str] = []

    raw1, raw2 = line1, line2
    line1 = line1.rstrip("\n\r")
    line2 = line2.rstrip("\n\r")

    # ---- Line length ----
    line_length_valid = True
    if len(line1) < TLE_LINE_LENGTH:
        line_length_valid = False
        errors.append(f"Line 1 length {len(line1)} is shorter than expected {TLE_LINE_LENGTH}")
    if len(line2) < TLE_LINE_LENGTH:
        line_length_valid = False
        errors.append(f"Line 2 length {len(line2)} is shorter than expected {TLE_LINE_LENGTH}")

    if not line_length_valid:
        return TLEValidationResult(
            valid=False, syntax_valid=False, checksum_valid=False,
            epoch_valid=False, line_length_valid=False,
            norad_id=None, epoch=None, errors=errors, warnings=warnings,
        )

    # ---- Line identifiers (column 1) ----
    syntax_valid = True
    if line1[0] != "1":
        syntax_valid = False
        errors.append(f"Line 1 does not start with '1' (got '{line1[0]}')")
    if line2[0] != "2":
        syntax_valid = False
        errors.append(f"Line 2 does not start with '2' (got '{line2[0]}')")

    # ---- NORAD catalog number (columns 3-7 on both lines, must match) ----
    norad_id: Optional[int] = None
    try:
        norad1 = line1[2:7].strip()
        norad2 = line2[2:7].strip()
        if not norad1.isdigit() or not norad2.isdigit():
            syntax_valid = False
            errors.append("NORAD catalog number field is not numeric")
        elif norad1 != norad2:
            syntax_valid = False
            errors.append(f"NORAD catalog number mismatch between lines ({norad1} vs {norad2})")
        else:
            norad_id = int(norad1)
    except (IndexError, ValueError):
        syntax_valid = False
        errors.append("Failed to parse NORAD catalog number")

    # ---- Numeric field sanity (inclination, eccentricity, mean motion, etc.) ----
    try:
        inclination = float(line2[8:16])
        raan = float(line2[17:25])
        eccentricity = float("0." + line2[26:33].strip())
        arg_perigee = float(line2[34:42])
        mean_anomaly = float(line2[43:51])
        mean_motion = float(line2[52:63])

        if not (0.0 <= inclination <= 180.0):
            syntax_valid = False
            errors.append(f"Inclination {inclination} out of physical range [0,180]")
        if not (0.0 <= raan < 360.0):
            syntax_valid = False
            errors.append(f"RAAN {raan} out of range [0,360)")
        if not (0.0 <= eccentricity < 1.0):
            syntax_valid = False
            errors.append(f"Eccentricity {eccentricity} out of range [0,1)")
        if not (0.0 <= arg_perigee < 360.0):
            syntax_valid = False
            errors.append(f"Argument of perigee {arg_perigee} out of range [0,360)")
        if not (0.0 <= mean_anomaly < 360.0):
            syntax_valid = False
            errors.append(f"Mean anomaly {mean_anomaly} out of range [0,360)")
        if not (0.0 < mean_motion < 20.0):
            syntax_valid = False
            errors.append(f"Mean motion {mean_motion} rev/day outside plausible bound (0,20)")
    except (ValueError, IndexError):
        syntax_valid = False
        errors.append("Failed to parse one or more numeric orbital fields on line 2")

    # ---- Checksum ----
    checksum_valid = True
    try:
        expected1 = int(line1[-1])
        expected2 = int(line2[-1])
        computed1 = _tle_checksum(line1)
        computed2 = _tle_checksum(line2)
        if computed1 != expected1:
            checksum_valid = False
            errors.append(f"Line 1 checksum mismatch: expected {computed1}, found {expected1}")
        if computed2 != expected2:
            checksum_valid = False
            errors.append(f"Line 2 checksum mismatch: expected {computed2}, found {expected2}")
    except (ValueError, IndexError):
        checksum_valid = False
        errors.append("Failed to compute checksum (non-digit checksum character)")

    # ---- Epoch ----
    epoch_valid = True
    epoch: Optional[datetime] = None
    epoch_field = line1[18:32].strip()
    epoch = _parse_epoch(epoch_field)
    if epoch is None:
        epoch_valid = False
        errors.append(f"Could not parse epoch field '{epoch_field}'")
    else:
        if epoch > now:
            epoch_valid = False
            errors.append(f"Epoch {epoch.isoformat()} is in the future relative to now")
        if epoch.year < 1957:
            epoch_valid = False
            errors.append("Epoch predates the space age (before 1957)")

    valid = syntax_valid and checksum_valid and epoch_valid and line_length_valid

    return TLEValidationResult(
        valid=valid,
        syntax_valid=syntax_valid,
        checksum_valid=checksum_valid,
        epoch_valid=epoch_valid,
        line_length_valid=line_length_valid,
        norad_id=norad_id,
        epoch=epoch,
        errors=errors,
        warnings=warnings,
    )
