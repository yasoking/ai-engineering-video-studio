
"""
Strict JSON parser for AI Engineering Video Studio.

Version: 1.0.0
"""

import json
import math


MAX_JSON_DEPTH = 64


class StrictJSONError(ValueError):
    """Invalid or unsupported JSON input."""


def reject_duplicate_keys(pairs):

    result = {}

    for key, value in pairs:

        if key in result:
            raise StrictJSONError(
                f"Duplicate JSON property: {key}"
            )

        result[key] = value

    return result


def reject_constant(value):

    raise StrictJSONError(
        f"Non-standard JSON constant: {value}"
    )


def parse_finite_float(value):

    number = float(value)

    if not math.isfinite(number):
        raise StrictJSONError(
            "Non-finite numeric value."
        )

    return number


def verify_structure(payload):

    stack = [(payload, 0)]

    while stack:

        value, depth = stack.pop()

        if depth > MAX_JSON_DEPTH:
            raise StrictJSONError(
                "JSON nesting exceeds maximum depth."
            )

        if isinstance(value, dict):

            for child in value.values():
                stack.append((child, depth + 1))

        elif isinstance(value, list):

            for child in value:
                stack.append((child, depth + 1))

        elif isinstance(value, float):

            if not math.isfinite(value):
                raise StrictJSONError(
                    "Non-finite numeric value."
                )


def strict_json_loads(raw):

    try:

        payload = json.loads(
            raw,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_constant,
            parse_float=parse_finite_float
        )

        verify_structure(payload)

        return payload

    except StrictJSONError:
        raise

    except RecursionError as error:

        raise StrictJSONError(
            "JSON nesting exceeds parser limits."
        ) from error

    except (ValueError, UnicodeError, OverflowError) as error:

        raise StrictJSONError(
            "Invalid JSON syntax or numeric value."
        ) from error
