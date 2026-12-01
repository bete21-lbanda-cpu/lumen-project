# FY2025 SARIMAX and XGBoost errors

The individual panel pools common observed targets across all ten model families. The combined panel sums the fixed 31-station roster and requires the common support of all ten families and three baselines. Both are Ausgrid FY2025 results. The CSV retains source precision. All 12 rows were cross-checked against the final model selection export.

MAPE averages absolute percentage errors over eligible actuals greater than the study threshold of 0.000001 MW. WAPE divides summed absolute error by summed absolute actual demand on its scored support. MAE and RMSE are in MW. An approved row identifies the model used for that horizon in the portable adapter.

| Scope | Panel | Model | Steps | Approved | MAE MW | RMSE MW | MAPE % | WAPE % | Scored points | MAPE points |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| Individual | all_ten_families | sarimax | 4 | yes | 0.656 | 1.141 | 5.195 | 3.424 | 44196 | 44180 |
| Individual | all_ten_families | xgboost | 4 | no | 1.048 | 1.660 | 9.741 | 5.466 | 44196 | 44180 |
| Individual | all_ten_families | sarimax | 96 | no | 1.944 | 2.957 | 15.385 | 10.129 | 1057405 | 1057135 |
| Individual | all_ten_families | xgboost | 96 | yes | 1.601 | 2.618 | 13.181 | 8.344 | 1057405 | 1057135 |
| Individual | all_ten_families | sarimax | 672 | no | 3.033 | 4.328 | 25.348 | 15.770 | 7291267 | 7289362 |
| Individual | all_ten_families | xgboost | 672 | yes | 1.997 | 3.175 | 15.793 | 10.386 | 7291267 | 7289362 |
| Combined 31 | matched_all_13 | sarimax | 4 | yes | 12.520 | 18.578 | 2.125 | 2.103 | 1354 | 1354 |
| Combined 31 | matched_all_13 | xgboost | 4 | no | 22.960 | 33.628 | 3.856 | 3.857 | 1354 | 1354 |
| Combined 31 | matched_all_13 | sarimax | 96 | no | 46.201 | 64.157 | 7.950 | 7.772 | 32358 | 32358 |
| Combined 31 | matched_all_13 | xgboost | 96 | yes | 37.905 | 58.039 | 6.293 | 6.377 | 32358 | 32358 |
| Combined 31 | matched_all_13 | sarimax | 672 | no | 73.287 | 95.449 | 12.739 | 12.322 | 221614 | 221614 |
| Combined 31 | matched_all_13 | xgboost | 672 | yes | 50.473 | 74.261 | 8.360 | 8.486 | 221614 | 221614 |
