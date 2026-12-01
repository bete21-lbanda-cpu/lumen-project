# Shared scoring protocol for the statistical and AI forecasts

This implementation uses the exact issue, lead, station and target axes from the preserved AI alignment files. Issue timestamps and all actual values and missing masks are checked against the canonical archive. AI forecasts and baseline values are interpreted at their original storage precision. The score uses the common float64 observed actuals, without target imputation or negative clipping.

Both families use the same mask and definitions within each panel. The ten-family panel intersects availability across ETS, ARIMA, SARIMA, SARIMAX, Prophet, Extra Trees, Random Forest, XGBoost, LSTM and Transformer. The plus-baselines panel also intersects the persistence, daily and weekly seasonal-naive predictions. A separate individual panel keeps each model's scoreable support. The file masks_h*.npz includes per-model availability and common masks. Pairwise masks pairwise_points_h*.npz contain bit-packed pointwise observed masks for each unordered model pair. Unpack with np.unpackbits(array, count=np.prod(shape)).reshape(shape). These masks use issue, lead and station axis order. Individual unavailable issues have cause codes in station checkpoints.

Scoring cohorts cover original observed points, complete observed curves, and complete curves accepted by the legacy repeat-quality target mask. Complete-curve cohorts require every requested lead to have both an observed target and an eligible forecast from all panel members. Pairwise comparisons use observed points. Legacy operational input history eligibility is stored separately. The AI and statistical experiments each preserve their own compatible trailing-week input gate and original model availability.

- MAE, RMSE and bias use MW. Bias is forecast minus actual.
- WAPE is total absolute error divided by total absolute actual demand times 100, when the denominator exceeds 0.000001 MW. For MAPE use actual values greater than 0.000001 MW.
- MASE averages absolute forecast errors divided by each station's development mean absolute lag-96 error. The scale uses only original valid pairs in the development fit view. Validation recalculates scales from the appropriate pre-origin development history.
- Normalised RMSE is 100 times the root mean squared error after dividing each point's error by the station's mean absolute development demand. For MASE and NRMSE, exclude points whose development scale is undefined or too small. The score table gives denominators in points.
- R² uses the sum of squared residuals against the total sum of squares of the observed actuals on that row's mask. A degenerate total sum of squares yields a blank value.
- Peak magnitude MAE, underforecast magnitude and peak timing use complete forecast and observation curves from the declared mask. Timing uses the first maximum in a tie and is reported in hours.
- Target availability is eligible actuals divided by possible points. Individual coverage uses eligible actuals with an available prediction divided by eligible actuals. Common coverage uses shared scored points divided by eligible actuals. The unavailable forecast rate is based on potential grid points. The issue-level failure table separately distinguishes fit failure, forecast failure and history ineligibility.
- Improvements in MAE against the three baselines use the shared plus-baselines mask and a positive reference error.
- Pooled scores weigh points equally, or full curves equally for peak metrics. For equal-station scores take the arithmetic mean of defined station-level metrics. Equal-station rows retain the pooled support counts and record how many stations have scored points.
- FY2025 months are grouped by issue month, including the April 2024 endpoint. Weekday/weekend and peak/off-peak use the target timestamp, with peak defined for this analysis as 16:00 to before 22:00 source wall-clock time. No split alters the forecast issue schedule.
- Blank scores represent empty support or undefined denominators, including the June development hour and day.

Raw statistical inputs compatible with the existing AI importer use origins, stations, actual, ets, arima, sarima, sarimax and prophet as keys. The statistical runner computes the shared tables here and does not invoke the AI exporter in place.

