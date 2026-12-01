# Integration verification report

**Result: passed.** The portable release was copied to a different path with spaces. Its tests ran from a different working directory through Python isolated mode with automatic site loading disabled. Runtime dependencies were staged from the recorded installed distributions. The runner asserted that package and numerical module imports resolved only to the relocated copy and staged dependencies. No model, data or source file was imported from the research workspaces during inference verification.

- 9 integration tests passed. The CLI was also verified as a strict JSON backend adapter from outside the relocated package folder.
- All five model families loaded. All 31 stations and all three requested prefixes were checked.
- Two original archived issue times per family were checked on the full 672-step saved paths, for 208,320 station forecast values. The highest absolute difference was **5.684341886e-14 MW**. The comparison used absolute tolerance 0.00004 MW and relative tolerance 0.000004.
- Individual forecasts and aggregate totals use the same values. The approved day and week XGBoost outputs have matching 96-point prefixes.
- Statistical updates used chronological post-state values and were verified with changed input and endpoint replay checks.
- Tests covered missing values, 167/168 observed-reading boundary, exact station roster, malformed or missing grid intervals, unknown station rejection, reversed station ordering and incomplete aggregate handling.
- The test suite forced and verified each of the three labelled whole-family alternatives. An incomplete alternative cannot fill an aggregate and is never mixed with the primary.
- The artifact checksum test changed a copied endpoint state and verified rejection. The test restored the staged copy only.
- Source inventory entries matched after packaging: 220 AI and 2297 statistical.

This is standalone package acceptance on archived Ausgrid inputs. The dashboard source was not available, and this run did not test dashboard ingestion, database connectivity, or live ESCOM operation. The verification used staged pinned distributions and did not exercise installation from a public index. See INTEGRATION_GUIDE.md and evidence/integration_test_log.txt.
