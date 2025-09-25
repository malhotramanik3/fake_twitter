from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import yaml
from lxml import etree
from robot.api import logger


@dataclass
class MappingRule:
    name: str
    json_path: str
    xpath: str
    type_name: Optional[str] = None
    strip: bool = False
    lower: bool = False
    upper: bool = False
    case_insensitive: bool = False
    comparator: str = "equals"  # equals | contains


class MappingLibrary:
    """Robot Framework library to compare JSON and XML by mapping rules.

    Keywords:
        - Compare JSON To XML Using Mapping
        - Should All Mappings Pass
        - Save Results As JSON
    """

    ROBOT_LIBRARY_SCOPE = "TEST SUITE"

    def __init__(self) -> None:
        self._last_results: List[Dict[str, Any]] = []

    # ===================== Public Robot Keywords =====================
    def compare_json_to_xml_using_mapping(self, json_path: str, xml_path: str, mapping_yaml_path: str) -> List[Dict[str, Any]]:
        """Compare JSON to XML using YAML mapping rules.

        Returns a list of result dictionaries with keys:
            name, json_path, xpath, json_value, xml_value, passed, message
        """
        json_doc = self._load_json_file(json_path)
        xml_tree = self._load_xml_file(xml_path)
        rules = self._load_mapping_rules(mapping_yaml_path)

        results: List[Dict[str, Any]] = []
        for rule in rules:
            json_value, json_ok, json_err = self._get_value_from_json(json_doc, rule.json_path)
            xml_value, xml_ok, xml_err = self._get_value_from_xml(xml_tree, rule.xpath)

            if not json_ok or not xml_ok:
                message = self._join_nonempty([json_err, xml_err]) or "Failed to extract one or more values"
                passed = False
                results.append({
                    "name": rule.name,
                    "json_path": rule.json_path,
                    "xpath": rule.xpath,
                    "json_value": json_value,
                    "xml_value": xml_value,
                    "passed": passed,
                    "message": message,
                })
                continue

            try:
                left = self._apply_type_and_transforms(json_value, rule)
                right = self._apply_type_and_transforms(xml_value, rule)
                passed, message = self._compare_values(left, right, rule)
            except Exception as exc:  # noqa: BLE001 (explicit handling to surface mapping errors)
                passed = False
                message = f"Comparison failed: {exc}"

            result = {
                "name": rule.name,
                "json_path": rule.json_path,
                "xpath": rule.xpath,
                "json_value": json_value,
                "xml_value": xml_value,
                "passed": passed,
                "message": message,
            }
            results.append(result)

        self._last_results = results
        for res in results:
            status = "PASS" if res["passed"] else "FAIL"
            logger.info(f"[{status}] {res['name']}: JSON({res['json_path']})='{res['json_value']}' vs XML({res['xpath']})='{res['xml_value']}' -> {res['message']}")
        return results

    def should_all_mappings_pass(self) -> None:
        """Assert that the last comparison results contain only passes."""
        if not self._last_results:
            raise AssertionError("No comparison results available. Run 'Compare JSON To XML Using Mapping' first.")
        failures = [r for r in self._last_results if not r.get("passed")]
        if failures:
            details = "; ".join(f"{f['name']}: {f['message']}" for f in failures)
            raise AssertionError(f"Some mappings failed: {details}")

    def save_results_as_json(self, output_path: str) -> None:
        """Save the last comparison results to a JSON file."""
        directory = os.path.dirname(os.path.abspath(output_path))
        if directory and not os.path.exists(directory):
            os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(self._last_results, f, indent=2, ensure_ascii=False)
        logger.info(f"Saved results to {output_path}")

    # ===================== Internals =====================
    def _load_json_file(self, path: str) -> Any:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _load_xml_file(self, path: str) -> etree._ElementTree:
        parser = etree.XMLParser(remove_blank_text=True)
        return etree.parse(path, parser)

    def _load_mapping_rules(self, path: str) -> List[MappingRule]:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        if not isinstance(data, dict) or "mappings" not in data or not isinstance(data["mappings"], list):
            raise ValueError("Mapping YAML must contain a top-level 'mappings' list")

        rules: List[MappingRule] = []
        for idx, entry in enumerate(data["mappings" ], start=1):
            if not isinstance(entry, dict):
                raise ValueError(f"Mapping at index {idx} must be a dictionary")
            name = str(entry.get("name") or f"mapping {idx}")
            json_path = entry.get("json")
            xpath = entry.get("xpath")
            if not json_path or not xpath:
                raise ValueError(f"Mapping '{name}' must define 'json' and 'xpath'")
            rules.append(MappingRule(
                name=name,
                json_path=str(json_path),
                xpath=str(xpath),
                type_name=(str(entry.get("type")) if entry.get("type") is not None else None),
                strip=bool(entry.get("strip", False)),
                lower=bool(entry.get("lower", False)),
                upper=bool(entry.get("upper", False)),
                case_insensitive=bool(entry.get("case_insensitive", False)),
                comparator=str(entry.get("comparator", "equals")),
            ))
        return rules

    # ---- JSON path extraction (dot path with [index])
    def _get_value_from_json(self, document: Any, path: str) -> Tuple[Any, bool, Optional[str]]:
        try:
            tokens = self._parse_json_path(path)
            current: Any = document
            for token in tokens:
                if isinstance(token, str):
                    if not isinstance(current, dict) or token not in current:
                        return None, False, f"JSON path '{path}' not found at key '{token}'"
                    current = current[token]
                else:  # int index
                    if not isinstance(current, list):
                        return None, False, f"JSON path '{path}' expected list for index {token}"
                    if token < 0 or token >= len(current):
                        return None, False, f"JSON path '{path}' index {token} out of range"
                    current = current[token]
            return current, True, None
        except Exception as exc:  # noqa: BLE001
            return None, False, f"Error reading JSON path '{path}': {exc}"

    _json_token_regex = re.compile(r"(\\.|[^.\\[\]])+")

    def _parse_json_path(self, path: str) -> List[Any]:
        tokens: List[Any] = []
        i = 0
        while i < len(path):
            if path[i] == '.':
                i += 1
                continue
            # parse key
            m = self._json_token_regex.match(path, i)
            if not m:
                raise ValueError(f"Invalid JSON path near '{path[i:]}'")
            key = m.group(0).replace("\\.", ".")
            tokens.append(key)
            i = m.end()
            # parse zero or more [index]
            while i < len(path) and path[i] == '[':
                j = path.find(']', i)
                if j == -1:
                    raise ValueError(f"Unclosed '[' in JSON path: {path}")
                idx_str = path[i+1:j].strip()
                if not idx_str.isdigit():
                    raise ValueError(f"Non-integer index in JSON path: '{idx_str}'")
                tokens.append(int(idx_str))
                i = j + 1
            if i < len(path) and path[i] not in '.[':
                raise ValueError(f"Unexpected character '{path[i]}' in JSON path: {path}")
        return tokens

    # ---- XML XPath extraction
    def _get_value_from_xml(self, tree: etree._ElementTree, xpath: str) -> Tuple[Any, bool, Optional[str]]:
        try:
            # Attempt to get a scalar using string() if possible
            try:
                value = tree.xpath(f"string({xpath})")
                # If string() returns empty but the node/attribute exists with empty text, we accept empty string
                if value is not None and value != "":
                    return value, True, None
            except Exception:
                # Fall through to standard evaluation
                pass

            result = tree.xpath(xpath)
            if isinstance(result, list):
                if not result:
                    return None, False, f"XPath '{xpath}' returned no results"
                first = result[0]
                if isinstance(first, etree._Element):
                    return (first.text or ""), True, None
                return first, True, None
            return result, True, None
        except Exception as exc:  # noqa: BLE001
            return None, False, f"Error evaluating XPath '{xpath}': {exc}"

    # ---- Transforms and comparison
    def _apply_type_and_transforms(self, value: Any, rule: MappingRule) -> Any:
        coerced = self._coerce_type(value, rule.type_name)
        if isinstance(coerced, str):
            text = coerced
            if rule.strip:
                text = text.strip()
            if rule.lower and rule.upper:
                # If both are requested, lower wins to maintain determinism
                text = text.lower()
            elif rule.lower:
                text = text.lower()
            elif rule.upper:
                text = text.upper()
            return text
        return coerced

    def _coerce_type(self, value: Any, type_name: Optional[str]) -> Any:
        if type_name is None:
            return value
        if type_name == "string":
            return "" if value is None else str(value)
        if type_name == "int":
            return int(value)
        if type_name == "float":
            return float(value)
        if type_name == "bool":
            if isinstance(value, bool):
                return value
            if isinstance(value, str):
                normalized = value.strip().lower()
                if normalized in {"true", "1", "yes", "y"}:
                    return True
                if normalized in {"false", "0", "no", "n"}:
                    return False
                raise ValueError(f"Cannot parse bool from '{value}'")
            return bool(value)
        raise ValueError(f"Unsupported type coercion: {type_name}")

    def _compare_values(self, left: Any, right: Any, rule: MappingRule) -> Tuple[bool, str]:
        comparator = rule.comparator.lower().strip()

        # Normalize strings for case-insensitive comparisons
        if rule.case_insensitive:
            if isinstance(left, str):
                left = left.lower()
            if isinstance(right, str):
                right = right.lower()

        if comparator == "equals":
            passed = left == right
            return passed, ("equal" if passed else f"not equal: {left!r} != {right!r}")
        if comparator == "contains":
            if not isinstance(left, str) or not isinstance(right, str):
                return False, "'contains' comparator requires string values"
            passed = left in right or right in left
            return passed, ("contains" if passed else f"no containment between {left!r} and {right!r}")
        raise ValueError(f"Unsupported comparator: {rule.comparator}")

    @staticmethod
    def _join_nonempty(parts: List[Optional[str]]) -> str:
        return "; ".join([p for p in parts if p])

