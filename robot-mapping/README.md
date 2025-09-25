Robot Framework XML↔JSON Mapping Comparator

Overview
This project provides a Robot Framework library implemented in Python to compare values between a JSON document and an XML document using simple mapping rules defined in YAML.

Features
- Define field mappings with JSON dot-paths and XML XPath expressions
- Optional type coercion (string, int, float, bool)
- Optional normalization (strip, lower, upper) and case-insensitive comparison
- Comparison modes: equals (default) or contains
- Robot keywords to compare and assert, plus save results as JSON

Project Structure
- resources/MappingLibrary.py: Robot library implementation
- tests/compare_mappings.robot: Example Robot test suite
- data/example.json: Sample JSON
- data/example.xml: Sample XML
- data/mapping.yaml: Sample mapping rules

Quickstart
1) Create a virtual environment and install dependencies

```bash
python3 -m venv .venv
./.venv/bin/pip install -U pip
./.venv/bin/pip install -r requirements.txt
```

2) Run the example suite

```bash
./.venv/bin/robot -d output tests/compare_mappings.robot
```

3) Inspect results
- Console log shows per-mapping comparisons
- `output/report.html` and `output/log.html` contain Robot results
- `output/results.json` contains comparison details written by the library

Mapping Rules (YAML)
Each mapping entry compares a value from JSON to a value from XML.

Example (`data/mapping.yaml`):

```yaml
mappings:
  - name: user id
    json: user.id
    xpath: /root/user/@id
    type: int

  - name: user name
    json: user.name
    xpath: /root/user/name
    strip: true

  - name: first item title (case-insensitive)
    json: items[0].title
    xpath: /root/items/item[1]/title
    case_insensitive: true
```

Supported mapping options per entry
- json: JSON dot-path with optional array indices, e.g. `a.b[0].c`
- xpath: XML XPath expression
- name: Optional label for easier debugging
- type: string|int|float|bool (applied to both sides)
- strip: true|false
- lower: true|false
- upper: true|false
- case_insensitive: true|false
- comparator: equals|contains (default equals)

Customizing
- Add or modify mappings in `data/mapping.yaml`
- Point the test to your files or call the library keywords from your own Robot suites

Keywords
- Compare JSON To XML Using Mapping    <json_path>    <xml_path>    <mapping_yaml>
- Should All Mappings Pass
- Save Results As JSON    <output_path>

License
MIT

