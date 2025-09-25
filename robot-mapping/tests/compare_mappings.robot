*** Settings ***
Library    ${CURDIR}/../resources/MappingLibrary.py

*** Test Cases ***
Compare JSON And XML Using Mapping
    ${results}=    Compare JSON To XML Using Mapping    ${CURDIR}/../data/example.json    ${CURDIR}/../data/example.xml    ${CURDIR}/../data/mapping.yaml
    Should All Mappings Pass
    Save Results As JSON    ${OUTPUT DIR}/results.json
