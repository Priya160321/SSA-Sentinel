"""Validation and normalization for the OMM-field JSON subset used by GP providers."""
from __future__ import annotations

import math
from datetime import datetime, timezone

SUPPORTED_METADATA = {
    "CENTER_NAME": "EARTH",
    "REF_FRAME": "TEME",
    "TIME_SYSTEM": "UTC",
    "MEAN_ELEMENT_THEORY": "SGP4",
}
NUMERIC_FIELDS = (
    "ECCENTRICITY", "INCLINATION", "RA_OF_ASC_NODE", "ARG_OF_PERICENTER",
    "MEAN_ANOMALY", "MEAN_MOTION", "BSTAR", "MEAN_MOTION_DOT", "MEAN_MOTION_DDOT",
)
PROVIDER_DEFAULTS = {
    "CLASSIFICATION_TYPE": "U", "EPHEMERIS_TYPE": "0", "ELEMENT_SET_NO": "0",
    "REV_AT_EPOCH": "0", "BSTAR": "0", "MEAN_MOTION_DOT": "0", "MEAN_MOTION_DDOT": "0",
}
REQUIRED = ("OBJECT_ID", "EPOCH", "ECCENTRICITY", "INCLINATION", "RA_OF_ASC_NODE",
            "ARG_OF_PERICENTER", "MEAN_ANOMALY", "MEAN_MOTION")


def normalize_omm(value: dict, expected_object_id: str | None = None) -> tuple[dict, datetime | None, list[str]]:
    provided = {str(k).upper() for k in value}
    fields = {str(k).upper(): v for k, v in value.items()}
    fields = {**PROVIDER_DEFAULTS, **fields}
    errors: list[str] = []
    for name in REQUIRED:
        if fields.get(name) in (None, ""):
            errors.append(f"missing_{name.lower()}")
    for name, expected in SUPPORTED_METADATA.items():
        actual = str(fields.get(name, "")).upper()
        if actual != expected:
            errors.append(f"unsupported_{name.lower()}:{actual or 'missing'}")

    object_id = str(fields.get("NORAD_CAT_ID") or fields.get("OBJECT_ID") or "").strip()
    if not object_id:
        errors.append("missing_object_id")
    elif len(object_id) > 128:
        errors.append("object_id_too_long")
    elif expected_object_id is not None and object_id != expected_object_id:
        errors.append(f"unexpected_object_id:{object_id}:expected:{expected_object_id}")
    epoch = None
    try:
        epoch = datetime.fromisoformat(str(fields["EPOCH"]).replace("Z", "+00:00"))
        if epoch.tzinfo is None:
            # OMM timestamps without an offset inherit UTC from TIME_SYSTEM.
            epoch = epoch.replace(tzinfo=timezone.utc)
        epoch = epoch.astimezone(timezone.utc)
        fields["EPOCH"] = epoch.strftime("%Y-%m-%dT%H:%M:%S.%f")
    except (KeyError, TypeError, ValueError):
        errors.append("invalid_epoch")
    for name in NUMERIC_FIELDS:
        try:
            number = float(fields[name])
            if not math.isfinite(number):
                raise ValueError
            fields[name] = str(number)
        except (KeyError, TypeError, ValueError):
            if name not in REQUIRED:
                if name in provided:
                    errors.append(f"invalid_{name.lower()}")
                else:
                    fields[name] = "0"
                continue
            fields[name] = None
            errors.append(f"invalid_{name.lower()}")
    for name, low, high, inclusive in (
        ("ECCENTRICITY", 0, 1, False), ("INCLINATION", 0, 180, True),
        ("RA_OF_ASC_NODE", 0, 360, False), ("ARG_OF_PERICENTER", 0, 360, False),
        ("MEAN_ANOMALY", 0, 360, False), ("MEAN_MOTION", 0, 20, False),
    ):
        try:
            n = float(fields[name])
            if n < low or (n > high if inclusive else n >= high):
                errors.append(f"out_of_range_{name.lower()}")
        except (KeyError, TypeError, ValueError):
            pass
    if not str(fields.get("NORAD_CAT_ID", "")).isdigit():
        errors.append("missing_numeric_catalogue_number_for_sgp4")
    fields["NORAD_CAT_ID"] = str(fields.get("NORAD_CAT_ID", ""))
    fields["OBJECT_ID"] = str(fields.get("OBJECT_ID", ""))
    if fields.get("OBJECT_NAME") is not None and len(str(fields["OBJECT_NAME"])) > 128:
        errors.append("object_name_too_long")
        fields["OBJECT_NAME"] = None
    return fields, epoch, list(dict.fromkeys(errors))
