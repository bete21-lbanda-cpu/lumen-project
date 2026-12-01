# Canonical development-data rebuild

The user confirmed Strathfield South 132/11 kV and Waverley 132/11 kV as the two intended stations replacing the mislabeled Sefton/Surry Hills columns. The other 29 station names were retained.

All five development-year archives were downloaded from the official Ausgrid data page. Every series was selected by full station name and voltage, checked against its internal station label and MW unit, and aligned using its date and quarter-hour columns. The FY2024 header/date format change is handled explicitly.

The original workbook and original cache were not changed. FY2025 was neither downloaded nor scored.

| Check | Result |
| --- | ---: |
| Selected stations | 31 |
| Development timestamps | 175,391 |
| Source-observed readings | 96.85% |
| Previously missing cells with published source readings | 1,165 |
| Observed values differing after identity/source alignment | 1,580,687 |
| Previously populated cells where the correctly identified source is missing | 69,471 |

Counts include changes required to use the user-selected station identities; they should not all be described as recovered missing values. In particular, Strathfield South has no published readings before May 2021 in these files. Those dates remain missing rather than receiving another station's demand. Its first fold still has about six months of available training observations.

The publisher also lacks all 3,168 readings in the previously identified 33-day Rose Bay gap. No data was invented for it. Long repeated profiles were confirmed in the publisher's FY2023 archive, but whether they represent measurements or estimates remains unconfirmed.

The first quality_v2 model rerun was stopped and marked DO_NOT_USE when the identity issue was found. The earlier prototype model scores used station-year mixtures and require re-evaluation on this correctly keyed source data. Do not use the earlier station-labelled scores as final findings.

Rebuild details and checksums are in source_rebuild_audit.json. Station-year comparison counts are in station_year_comparison.csv; station availability and first observed dates are in station_availability.csv.

Source: https://www.ausgrid.com.au/about-us/about-ausgrid/research-data-sets/distribution-zone-substation-data
