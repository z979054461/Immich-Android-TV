#!/usr/bin/env python3
"""Check Android strings across XML files. No SDK or third-party packages needed."""
import argparse
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
# Also discover new locales. Keep the shipping targets explicit so removing a
# whole directory cannot silently turn the check green.
MODULES = {
    ROOT / "app/src/main/res": {"fr", "ru", "zh-rCN"},
    ROOT / "mediaslider/mediaslider/src/main/res": {"ru", "zh-rCN"},
    ROOT / "mediaslider/app/src/main/res": set(),
}
LOCALE = re.compile(r"([a-z]{2,3}(?:-r(?:[A-Z]{2}|\d{3}))?|b\+[a-z]{2,3}(?:\+[A-Za-z0-9]+)*)(?:-|$)")
FORMAT = re.compile(
    r"%(?:(\d+)\$)?([-#+ 0,(<]{0,8})\d*(?:\.\d+)?"
    r"([bBhHsScCdoxXeEfgGaA%n]|[tT][a-zA-Z])"
)


def placeholders(text):
    """Compare argument numbers, conversions and multiplicity, allowing reordering."""
    result = []
    implicit = 0
    last = None
    for index, flags, conversion in FORMAT.findall(text):
        if conversion in ("%", "n"):
            continue
        if "<" in flags:
            if last is None:
                raise ValueError("relative placeholder without a previous argument")
        elif index:
            last = int(index)
            if last < 1:
                raise ValueError("placeholder numbers start at 1")
        else:
            # Explicit arguments do not advance Java Formatter's ordinary index.
            implicit += 1
            last = implicit
        result.append((last, conversion))
    return sorted(result)


def formats(node):
    """Return the signature per string, plural quantity or array position."""
    if node.get("translatable") == "false":
        return None
    if node.tag in ("string", "item"):
        items = [node]
    else:
        items = node.findall("item")
        # Reference-only lists already get translations via their target keys.
        if node.tag == "string-array" and items and all(
            (item.text or "").strip().startswith("@string/") for item in items
        ):
            return None

    result = {}
    for i, item in enumerate(items):
        slot = item.get("quantity") if node.tag == "plurals" else str(i)
        if node.tag == "plurals" and slot not in {"zero", "one", "two", "few", "many", "other"}:
            raise ValueError(f"invalid plural quantity {slot!r}")
        if slot in result:
            raise ValueError("missing or duplicate plural quantity")
        text = "".join(item.itertext())
        result[slot] = [] if node.get("formatted") == "false" else placeholders(text)
    if node.tag == "plurals" and "other" not in result:
        raise ValueError("missing plural quantity 'other'")
    return result


def read_values(directory, errors):
    values = {}
    for path in sorted(directory.glob("*.xml")):
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError, LookupError, ValueError) as exc:
            errors.append(f"{path}: XML error: {exc}")
            continue
        if root.tag != "resources":
            errors.append(f"{path}: expected a <resources> root")
            continue
        for node in root:
            kind = node.get("type") if node.tag == "item" else node.tag
            if kind not in ("string", "plurals", "string-array"):
                continue
            if not node.get("name"):
                errors.append(f"{path}: missing {kind} name")
                continue
            key = f"{kind}/{node.get('name')}"
            if key in values:
                errors.append(f"{path}: duplicate key {key} (also in {values[key][0]})")
                continue
            try:
                values[key] = (path, formats(node))
            except ValueError as exc:
                errors.append(f"{path}: {key}: {exc}")
    return values


def parents(locale):
    if locale.startswith("b+"):
        parts = locale.split("+")
        return [parts[1]] + ["+".join(parts[:i]) for i in range(3, len(parts))]
    return [locale.split("-r")[0]] if "-r" in locale else []


def check_res(res, required=()):
    errors = []
    default = read_values(res / "values", errors)
    if not (res / "values/strings.xml").is_file() or not default:
        errors.append(f"{res}: missing default values/strings.xml or no default keys")
    expected = {key for key, (_, sig) in default.items() if sig is not None}
    locales = {}
    shared = set()
    for directory in sorted(res.glob("values-*")):
        values = read_values(directory, errors)
        qualifier = directory.name[len("values-"):]
        match = LOCALE.match(qualifier)
        if not match or match[1] == "car":
            continue  # e.g. values-v23 and values-night only need valid XML
        if match[1] == qualifier:  # values-fr-night is an overlay, not a whole locale
            locales[qualifier] = values
            shared.update(parents(qualifier))
        # Check even overridden translations in a shared directory.
        for key, (path, translated) in values.items():
            if key not in expected:
                errors.append(f"{path}: extra key {key}")
                continue
            source, original = default[key]
            if translated is None:
                errors.append(f"{path}: {key} must be translatable")
                continue
            if key.startswith("string-array/") and len(original) != len(translated):
                errors.append(f"{path}: {key} array length differs from {source}")
            for slot, actual in translated.items():
                # Russian has more plural forms than English, Chinese fewer.
                wanted = original.get(slot, original.get("other"))
                if wanted is not None and actual != wanted:
                    errors.append(f"{path}: {key}[{slot}] placeholder mismatch: "
                                  f"{actual} vs {wanted} in {source}")

    # A regional translation can inherit from its parent, never the reverse.
    for locale in sorted((locales.keys() - shared) | set(required)):
        if locale not in locales:
            errors.append(f"{res}: missing locale values-{locale}")
            continue
        available = set(locales[locale])
        for parent in parents(locale):
            available.update(locales.get(parent, {}))
        for key in sorted(expected - available):
            errors.append(f"{res / ('values-' + locale)}: missing key {key} from {default[key][0]}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("res", type=Path, nargs="*", help="res directories (default: shipping modules)")
    errors = []
    for directory in parser.parse_args().res or MODULES:
        path = directory.resolve()
        errors.extend(check_res(path, MODULES.get(path, ())))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("Android translation checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
