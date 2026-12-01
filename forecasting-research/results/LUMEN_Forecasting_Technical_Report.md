# LUMEN Load Forecasting Technical Report

Final-year Electronics and Telecommunications Engineering project

## Abstract

The LUMEN forecasting investigation developed short-term station and combined-roster demand estimates from published Ausgrid quarter-hour readings. Five statistical and five AI model families were assessed using expanding development windows and a reserved FY2025 evaluation. The study compares observed-point errors, complete-curve peaks, paired uncertainty and 31-station inference cost. SARIMAX was approved for next-hour forecasting and XGBoost for next-day and next-week forecasting, with ETS, Random Forest and Extra Trees as eligible alternatives. The resulting package reproduces archived forecasts independently of the original research workspaces. This evidence supports a historical demonstration. Local ESCOM data, training and operational acceptance remain necessary for live deployment. [E13, E17–E24]

## Contents

1. Introduction
2. Dataset description
3. Data preparation
4. Statistical forecasting models
5. AI forecasting models
6. Feature engineering
7. Experimental methodology
8. Evaluation metrics
9. Individual substation forecasting results
10. Aggregated demand forecasting
11. Computational performance
12. Statistical significance
13. Engineering model selection
14. Final forecasting architecture
15. Dashboard integration
16. Limitations and future work
17. Conclusion

## Abbreviations

| Abbreviation | Meaning |
| --- | --- |
| AI | Artificial intelligence |
| ARIMA | Autoregressive integrated moving average |
| CPU | Central processing unit |
| ESCOM | Electricity Supply Corporation of Malawi |
| ETS | Error, trend and seasonal components |
| FFN | Feed-forward network |
| FY | Fiscal year |
| GELU | Gaussian error linear unit |
| HAC | Heteroskedasticity and autocorrelation consistent |
| IoT | Internet of Things |
| LSTM | Long short-term memory |
| MAE | Mean absolute error |
| MAP | Maximum a posteriori |
| MAPE | Mean absolute percentage error |
| MASE | Mean absolute scaled error |
| MW | Megawatt |
| NPZ | NumPy compressed array archive |
| NRMSE | Normalised root mean squared error |
| OLS | Ordinary least squares |
| P95 | 95th percentile |
| RAM | Random-access memory |
| RMSE | Root mean squared error |
| SARIMA | Seasonal ARIMA |
| SARIMAX | Seasonal ARIMA with exogenous regressors |
| SCADA | Supervisory control and data acquisition |
| WAPE | Weighted absolute percentage error |

# 1 Introduction

Short-term load forecasting estimates the active demand expected over coming intervals. An hourly forecast emphasizes recent fluctuations. A day-ahead or week-ahead demand curve depends more on recurring profiles and is exposed to changes in operating conditions. Downstream substation measurements and generation records refer to different measurement boundaries. Losses, power transfers and unmonitored loads can affect their relationship.

The LUMEN project investigated forecasting from measured substation demand as part of a wider monitoring and visualization system. ESCOM operational readings were unavailable to this work. Published Ausgrid data support method development and the historical demonstration. Persistence and seasonal-naïve forecasts serve as transparent reference methods. The experiment makes no measured comparison with an ESCOM production forecast.

The research objectives were to prepare a traceable station dataset, evaluate statistical and AI alternatives under a common protocol, assess forecast and runtime trade-offs at three planning horizons, and deliver repeatable station and aggregate inference. The aggregate covers the fixed study roster. The completed contribution includes a portable forecasting engine. The dashboard data flow and ESCOM deployment still require separate acceptance. [E01, E20, E24]

# 2 Dataset description

## 2.1 Measurement source and roster

Ausgrid publishes historical distribution zone substation data [R1]. The experiment uses active demand in megawatts (MW) on a 15-minute grid. Voltage suffixes identify station series and establish neither electrical coverage nor the absence of overlapping measurement boundaries. Power in MW and energy in MWh are distinct. A sum of errors across timestamp rows is a sum of MW terms over the scoring mask.

**Table 1. Canonical demand archive and observation counts [E02, E03]**

| Cohort | Start | End | Grid rows | Stations | Missing | Negative |
| --- | --- | --- | --- | --- | --- | --- |
| Development | 2019-05-01 00:15:00 | 2024-04-30 23:45:00 | 175,391 | 31 | 171,364 | 22 |
| FY2025 | 2024-05-01 00:00:00 | 2025-04-30 23:45:00 | 35,040 | 31 | 29,111 | 271 |
**Table 2. Fixed Ausgrid station roster with nominal voltage [E16]**

| Stations 1–11 | Stations 12–22 | Stations 23–31 |
| --- | --- | --- |
| Auburn 33/11kV | Gore Hill 33/11kV | North Sydney 132/11kV |
| Bankstown 132/11kV | Hornsby 132/11kV | Paddington 33/11kV |
| Blakehurst 33/11kV | Killarney 33/11kV | Pennant Hills 132/11kV |
| Campsie 33/11kV | Maroubra 132/11kV | Potts Hill 132/11kV |
| Castle Cove 132/11kV | Mascot 33/11kV | Pymble 33/11kV |
| City South 132/11kV | Meadowbank 132/11kV | Revesby 132/11kV |
| Clovelly 132/11kV | Menai 132/11kV | Rose Bay 132/11kV |
| Cronulla 132/11kV | Miranda 33/11kV | Strathfield South 132/11kV |
| Crows Nest 132/11kV | Mortdale 33/11kV | Waverley 132/11kV |
| Dalley St 132/11kV | Mosman 132/11kV |  |
| Dee Why West 33/11kV | Narrabeen 33/11kV |  |
![Canonical dataset and forecast archive structure [E02–E06, E09]](figures/dataset.png)

**Figure 1. Canonical dataset and forecast archive structure [E02–E06, E09]**

## 2.2 Time grid and storage

The source wall-clock convention is timezone-naive. A forecast issued at t uses readings through t. Lead h targets t plus 15h minutes. The canonical NPZ files contain station labels, integer quarter-hour ticks from spreadsheet epoch 1899-12-30 and a two-dimensional MW array. The quality registry aligns with the development grid. Raw predicted and actual forecast panels use issue, lead and station axes. The dataset and prediction key, dtype and shape inventory is provided in tables/dataset_array_inventory.csv.

Development spans May 2019 through April 2024. The first stored tick was 00:15 on 1 May 2019. The independent actuals start at 00:00 on 1 May 2024 and end in April 2025. The first issue sits at the final development endpoint and forecasts future targets. Fixed station ordering, compact array formats and explicit masks make the study auditable. They also tie it to this meter roster and its recorded source clock. [E02–E06, E09]

# 3 Data preparation

## 3.1 Source and identity correction

The workbook’s Sefton and Surry Hills columns matched Strathfield South and Waverley in the full FY2023 source check. The roster was corrected to the two user-confirmed 132/11 kV stations. Each year was rebuilt from publisher archives by full station label and checked against its MW unit and date/quarter-hour columns. The FY2024 format change was handled explicitly. Original workbook/cache and earlier runs were preserved. Prototype station-label scores from those mixed series are excluded from the ten-family comparison. [E04, E05]

The rebuild recovered 1,165 source-observed values where the old cache was missing. It recorded 1,580,687 differing observed values and 69,471 old populated cells missing in the correctly identified source. Most changes should not be described as recoveries. [E04]

## 3.2 Missing observations and quality rules

Neither canonical file has duplicate or missing timestamp rows within its recorded span. Individual meter cells may be unavailable. Strathfield South lacks published data before May 2021 in the development archives used here. The source also lacked all 3,168 values in the 33-day Rose Bay gap. These gaps remain missing. Observed negatives are retained. Sign alone does not diagnose sensor failure or physical reverse flow. The publisher’s long exact-repeat profiles remain unconfirmed by the data owner. The development fit view excluded 205,633 finite cells under the quarantine registry. Raw measurements and quality flags are separate. The primary independent panel uses original observed targets. A complete-curve quality sensitivity cohort is also available. The predecessor short-gap forward-fill setting is distinct from the final experiments. [E02–E06, E09]

## 3.3 Treatment and leakage controls

ETS advances its level and trend when a tick is missing and skips the measurement correction. Autoregressive fits use complete original tuples and carry a conditional value internally across a gap. Prophet fits observed timestamp-value pairs. AI models use computational placeholders accompanied by availability indicators. Rolling summaries use observed values. Training labels and evaluation actuals are never filled. Scale fitting, candidate screening and early stopping respect the development windows. FY2025 is opened for within-family evaluation after configurations are frozen. Cross-family engineering selection later uses FY2025 and therefore needs independent confirmation. [E07–E11]

# 4 Statistical forecasting models

## 4.1 Model foundation

Let B be the backshift, Byₜ = yₜ₋₁. Conventional ARIMA uses autoregressive and moving-average polynomials on a differenced process. Seasonal ARIMA adds polynomials in Bˢ, where s = 96 for this daily cycle. Regression with ARIMA errors writes yₜ = xₜᵀβ + uₜ and models the residual uₜ. These formulations describe the model class. The experiment used the conditional implementations below. [E07, E08, R2]

**Table 3. Frozen statistical model configurations [E07]**

| Family | Fitted specification | Estimator |
| --- | --- | --- |
| ETS | Additive errors, damped additive trend and daily seasonality | Bounded conditional innovations |
| ARIMA | (1,1,0), no drift | Conditional OLS |
| SARIMA | Daily AR at lag 96 | Bounded seasonal OLS |
| SARIMAX | Residual lags 1 / 96 / 97, daily and weekly Fourier orders 2 | Calendar OLS, bounded conditional residual least squares |
| Prophet | Additive linear, changepoint prior 0.03, seasonality prior 4.0 | SciPy additive MAP |
![Station-specific statistical inference paths [E07, E08]](figures/statistical.png)

**Figure 2. Station-specific statistical inference paths [E07, E08]**

## 4.2 ETS

With damped additive trend b, level ℓ, seasonal term s and damping φ, a one-step innovation is εₜ = yₜ − (ℓₜ₋₁ + φbₜ₋₁ + sₜ₋₉₆).

**(4.1) ℓₜ = ℓₜ₋₁ + φbₜ₋₁ + αεₜ, bₜ = φbₜ₋₁ + βεₜ, sₜ = sₜ₋₉₆ + γεₜ**

Future levels advance with the damped trend. The seasonal slot supplies the repeated daily adjustment. Initialization uses the first 28 days of the trimmed station series. The bounded fit minimizes conditional squared innovations after one day of warm-up. A failed L-BFGS-B attempt can retry with Powell. A missing tick advances trend and level without a seasonal correction. The recurrence is inexpensive and the states are interpretable. Persistent seasonal changes can degrade longer forecasts. [E07, E08]

## 4.3 ARIMA

Frozen ARIMA(1,1,0) fits Δyₜ = φ₁Δyₜ₋₁ + εₜ without drift and adds the recursively forecast changes back to the latest level. Statsmodels OLS fits observed complete tuples, with a minimum of 1,000 and a stationarity check. ARIMA(2,0,0) was screened. A separate native state-space ARIMA(1,0,1) diagnostic tested gap compatibility. It is distinct from the reported fit. The selected model is simple to update and omits an explicit daily cycle. [E07, E08]

## 4.4 SARIMA

The selected seasonal-only autoregression has uₜ = c + Φuₜ₋₉₆ + εₜ and is of order (0,0,0)(1,0,0)₉₆. It uses complete original predictor and response pairs, bounds the seasonal coefficient and recalculates the intercept. An alternative daily-plus-short-lag configuration was screened. Sparse state is efficient on the native grid. Its fixed seasonal dynamics can reproduce a previous day’s atypical load. [E07, E08]

## 4.5 SARIMAX

Stage one fits OLS with an intercept, weekend flag, two daily and two weekly Fourier pairs. Stage two applies bounded nonlinear least squares with an analytic Jacobian to the residual process.

**(4.2) uₜ = c + φuₜ₋₁ + Φuₜ₋₉₆ − φΦuₜ₋₉₇ + εₜ**

The multiplicative daily AR term entails an interaction at lag 97. The forecast recursively projects residuals and adds the fitted future calendar contribution. All exogenous inputs are available from the timestamp. This two-stage conditional estimate differs from joint state-space maximum likelihood. It is interpretable and responds to newly available observations, with an operational requirement for saved state and chronological replay. [E07, E08, E24]

## 4.6 Prophet

The theory decomposes demand into a trend, recurrent seasonal components and a residual [R3]. Here the linear trend includes hinge terms δⱼ max(t − τⱼ, 0). The fit uses eight changepoints, daily order eight, weekly order four, and yearly order four when the observed span reaches 730 days. The frozen changepoint and seasonality prior scales are 0.03 and 4.0. The Python Prophet package constructs features, serializes parameters and makes point predictions. The packaged CmdStan diagnostic returned WinError 623. The experiment fitted the additive linear MAP objective with SciPy L-BFGS-B, a Gaussian observation term, normal priors, Laplace changepoint penalties and an analytically profiled positive observation scale. The fit used nonnegative difference components to represent changepoint effects. Fixed fitted seasonality and trend permit deterministic replay but do not ingest newly observed deviations as rolling state corrections. The experiment did not provide Prophet uncertainty intervals. [E07, E08]

# 5 AI forecasting models

## 5.1 Model families and example construction

All five AI families are global. Each example carries a station identity and a station scale measured from the fitting window. The tree models predict a scalar for a given issue, station and lead. The neural decoders estimate a full residual path and add a historical seasonal reference. The configured sampling caps were 4,200 origin-station pairs in validation and 9,000 in final fits. Training rows for trees expand pairs over leads, including all four short leads and sampled longer leads. Distinguish rows, pairs and observed loss labels in the training logs. [E10–E12]

**Table 4. Frozen AI configuration and refit budget [E10]**

| Model | Candidate settings | Refit rounds |
| --- | --- | --- |
| Extra Trees | n_estimators=32, max_depth=13, min_samples_split=4, min_samples_leaf=5, max_features=0.8 | 32 |
| Random Forest | n_estimators=24, max_depth=12, min_samples_leaf=6, max_features=0.7, bootstrap=True | 24 |
| XGBoost | n_estimators=180, max_depth=5, learning_rate=0.09, subsample=0.85, colsample_bytree=0.85, reg_alpha=0.05, reg_lambda=2 | 136 |
| LSTM | context=96, width=24, layers=1, dropout=0.1, lr=0.002, batch=96, epochs=8 | 4 |
| Transformer | context=96, width=24, layers=1, dropout=0.1, lr=0.002, batch=96, epochs=8 | 6 |
![AI experiment architecture and output paths [E10, E11]](figures/ai.png)

**Figure 3. AI experiment architecture and output paths [E10, E11]**

## 5.2 Extra Trees and Random Forest

The two ensembles return the mean of their tree predictions and rescale it to MW. Extra Trees randomizes candidate cut points as well as candidate features [R4]. Its fit uses 32 trees, depth 13, split minimum 4, leaf minimum 5 and feature fraction 0.8. Random Forest bootstraps samples and subsamples features [R5]. It uses 24 trees, depth 12, leaf minimum 6 and feature fraction 0.7. Ensemble averaging reduces sensitivity to individual partitions. Fixed features and empirical leaves limit extrapolation. Inference work increases with the number of requested leads and trees. [E10–E12]

## 5.3 XGBoost

Boosted trees add successive corrections to a regularized objective [R6]. A typical prediction has the form f(x) = ΣₘηTₘ(x), with η the learning rate. The frozen fit used 136 rounds from a configured ceiling of 180. The candidate specifies depth 5, learning rate 0.09, row and column fractions 0.85 and regularization constants 0.05 (L1) and 2 (L2). Early stopping was chronological within development. Direct lead-conditioned inference handles nonlinear feature interactions at compact storage cost. Extrapolation to new station IDs or unfamiliar regimes remains unverified. [E10–E12]

## 5.4 LSTM

For LSTM, gates update memory and output. In standard notation Cₜ = fₜ ⊙ Cₜ₋₁ + iₜ ⊙ gₜ and hₜ = oₜ ⊙ tanh(Cₜ). This index advances over historical tokens [R7]. The frozen model reads twelve tokens spanning 96 ticks. Each token stores eight scaled readings, eight masks and four calendar channels. Learned projection maps width 20 to 24 and adds position. One LSTM layer encodes the sequence. The final token joins an 8-dimensional station embedding and a dense 32→672 head. A shared calendar and lead head uses 11→16→1 with GELU. The forecast adds both head outputs to the historical template. Dropout 0.1 precedes the path head. Recurrent dropout is zero with one layer. The frozen fit used four epochs. Final-token compression and the short context can limit response to irregular history. [E10–E12]

![Implemented LSTM history encoder and direct forecast heads [E10, E11]](figures/lstm.png)

**Figure 4. Implemented LSTM history encoder and direct forecast heads [E10, E11]**

## 5.5 Transformer

Scaled dot-product attention computes softmax(QKᵀ/√dₖ)V [R8]. The Transformer shares the input tokens and width 24 positional projection. Its one pre-normalized encoder layer uses four attention heads and a width 48 feed-forward block. The final token joins the 8-dimensional station embedding before the shared path head. The calendar head and historical reference operate as in the LSTM. The frozen fit used six epochs. Attention can relate nonadjacent history tokens and has pairwise token cost. All observed data in the encoder precede the forecast leads. There is no autoregressive decoder. [E10–E12]

![Implemented Transformer history encoder and direct forecast heads [E10, E11]](figures/transformer.png)

**Figure 5. Implemented Transformer history encoder and direct forecast heads [E10, E11]**

## 5.6 Neural training

AdamW uses learning rate 0.002, weight decay 0.001, batch size 96 and gradient norm clipping at 1. The training objective is MAE in scaled units over valid future labels. The validation procedure used a chronological inner split, an eight-epoch ceiling and patience of two epochs. The frozen refits use the selected number of epochs. These small architectures and budgets do not characterize the full performance of the neural model classes. [E10–E12]

# 6 Feature engineering

A station’s scale is median absolute observed demand from its split’s fitting data. Tree lags are issue, 1, 2, 4, 8, 16, 24, 48, 96, 192 and 672 quarter hours, each with its own availability flag. The four windows of 4, 16, 96 and 672 supply means, standard deviations, minima, maxima and observed fractions. The tree also consumes two demand changes, issue and target periodic features, lead and log lead, daily and weekly aligned values and flags, and station one-hot indicators. The latest weekly lag requires 673 rows including the issue. Every aligned reading is selected at or before issue. Exact column order appears in fitted metadata. [E11, E24]

![Direct lead-conditioned feature engineering [E11, E24]](figures/features.png)

**Figure 6. Direct lead-conditioned feature engineering [E11, E24]**

The neural reference prefers a valid prior-week aligned observation, then the last-day profile, then the observed recent-day mean. If unavailable it uses zero in scaled reference space. The original readings remain unchanged. All supported station forecasts require at least 168 accepted observations in the latest 672 intervals. The tree feature schema additionally requires the full aligned row grid.

The Monday demonstration used an issue of Sunday 5 May 2024 at 23:45 and targets from Monday 6 May 00:00 to 23:45. For the first lead, the tree pairs the known Monday calendar with issue-time demand, recent summaries and historical seasonal references. It computes every later lead without observing Monday demand. SARIMAX rolls forward the saved state updated through Sunday. The 31 forecasts sum at each common lead. The example used additional frozen inference at an issue outside the original day-ahead schedule. It is a demonstration and contributes no points to reported FY2025 performance. [E11, E16, E24]

![Archived Monday illustration using additional frozen inference. [E16]](figures/monday.png)

**Figure 7. Archived Monday illustration using additional frozen inference. [E16]**

# 7 Experimental methodology

## 7.1 Chronological design

The four expanding-window issues were 30 June, 30 September, 31 December 2023 and 31 March 2024, all at 23:45 in the source clock. At each issue, fit only from the preceding development history, preserve validation actuals after issue, and apply the same forecast lead axes. The available training span grows with the issue date. June had no scoreable next-hour or next-day actuals. Those cells remain undefined. The aggregate completeness rule excludes more validation points because every station must be present. [E09, E10, E15, E16]

![Training, validation and independent evaluation sequence [E07–E10, E15]](figures/method.png)

**Figure 8. Training, validation and independent evaluation sequence [E07–E10, E15]**

The AI June screen chose the fastest candidate within 5% of the lowest common AI MAE within each family. Other folds used the frozen candidate. The statistical experiment used a September four-station pilot and evaluated selected within-family configurations on all four origins. Final parameters were fitted only through 30 April 2024 23:45. The selected AI tree counts or epochs are recorded independently of candidate ceilings. Development uses split-specific scales and features. Neither the FY2025 demand labels nor their evaluation results determine these settings. [E07, E08, E10, E12]

## 7.2 Rolling reserved evaluation

FY2025 used a rotating daily issue hour with the development anchor added and horizon-specific removal of issues extending past reserve end. There were 366 hour, 365 day and 359 week issues. Each family issues a full 672-step path or its eligible prefix. Saved parameters are fixed during reserved evaluation. Newly observed values through issue drive recursive state updates or form current AI input features. A later observation never changes an earlier archived forecast. The experiment’s rolling hours differ from the proposed operational refresh at each accepted quarter hour. [E09, E10, E15]

## 7.3 Matched scoring and baselines

The ten-family station panel requires observed actuals and all ten predictions at a common issue, lead and station. When comparing baselines, the panel also requires all three baseline forecasts. The observed-point cohort can contain fragments of a curve. Peak evaluation requires complete paths. A separate legacy target-quality cohort applies additional policy. A pairwise availability mask also exists. The primary paired engineering comparisons deliberately use the same ten-family point mask. Equal-station summaries average defined station metrics while pooled metrics weight each eligible point equally. Neither count implies independent samples. Peak and off-peak breakdowns use target times. Months use issue month and include the April 2024 anchor. [E09, E13, E15]

Persistence repeats the original observed reading at the issue tick when it is available. Daily and weekly seasonal-naïve baselines reuse the latest aligned original demand from the corresponding seasonal cycle known at issue. Where the required reference is missing, the corresponding baseline is unavailable. Baseline improvements use identical support for candidate and reference. Chapter 9 distinguishes the resulting panels. [E09, E11, E15]

# 8 Evaluation metrics

Let eᵢ = ŷᵢ − yᵢ for a valid observed evaluation point and n the mask count. Sums and means below use the declared mask. A subset of positive targets is counted separately for MAPE. Station-specific scales are estimated from development or the appropriate earlier fold. [E09, E16, R2]

**(8.1) MAE = (1/n)Σ|eᵢ|    RMSE = √[(1/n)Σeᵢ²]    Bias = (1/n)Σeᵢ**

MAE measures typical absolute error and RMSE emphasizes large misses. Bias is signed and can be small when opposing errors cancel. All three are in MW.

**(8.2) WAPE = 100Σ|eᵢ|/Σ|yᵢ|    MAPE = mean[100|eᵢ|/yᵢ | yᵢ > 10⁻⁶ MW]**

WAPE uses a total absolute-demand denominator exceeding 10⁻⁶ MW. MAPE omits nonpositive targets at the stated threshold, which matters when comparing masks. Near-zero positive actuals can still dominate MAPE. No negative actual is clipped from other metrics.

**(8.3) MASE = mean(|eᵢ|/qₛ)    NRMSE = 100√mean[(eᵢ/aₛ)²]**

For station s, qₛ is the mean absolute lag-96 change on valid development pairs and aₛ is the mean absolute development demand. The NRMSE scale is distinct from the AI feature scale, which is a median. If a scale is undefined or too small, its points are omitted for that metric. For aggregate scores, derive both scales from complete accepted aggregate development history. MASE below one signals lower mean scaled absolute error than the development scaling reference. It is a separate statement from defeating the daily baseline on FY2025 matched points.

**(8.4) R² = 1 − Σeᵢ²/Σ(yᵢ − mean(y))²    Improvement = 100(MAEbaseline − MAEmodel)/MAEbaseline**

Degenerate R² and baseline denominators yield blank results. Relative improvement uses positive reference MAE on identical support. Negative improvement means larger MAE.

Target availability is eligible observed targets divided by scheduled possible points. Forecast coverage is observed eligible targets with a prediction divided by eligible targets. Common scoring coverage uses the shared point count in the numerator. Forecast unavailability can also be reported separately against the potential grid. For a complete path, peak magnitude error compares the two curve maxima. Peak timing error is the absolute separation of first maximum times, in hours. Underforecast magnitude averages max(0, actual maximum − forecast maximum). Aggregate exports also record frequency of a forecast maximum below the actual maximum and conditional shortfall when it occurs. An error exactly at the actual peak time has a different definition from an error between maxima. [E09, E16]

# 9 Individual substation forecasting results

## 9.1 Independent results

Table 5 compares pooled MAE, RMSE and WAPE for all ten model families on identical observed points. Use the full individual CSV for MAPE, MASE, NRMSE, R², bias, availability and curve support. The common point counts were 44,196, 1,057,405 and 7,291,267 for hour, day and week. The ten-family mask is distinct from the 13-member matched benchmark mask. [E13, E15]

**Table 5. Station FY2025 common-point errors in each cell as MAE (MW) / RMSE (MW) / WAPE (%) [E13]**

| Family | Hour | Day | Week |
| --- | --- | --- | --- |
| ETS | 0.780 / 1.273 / 4.066 | 3.744 / 5.546 / 19.506 | 4.210 / 6.079 / 21.892 |
| ARIMA | 0.941 / 1.493 / 4.906 | 5.077 / 7.434 / 26.456 | 5.446 / 7.825 / 28.322 |
| SARIMA | 1.961 / 3.235 / 10.228 | 1.949 / 3.259 / 10.158 | 2.963 / 4.364 / 15.409 |
| SARIMAX | 0.656 / 1.141 / 3.424 | 1.944 / 2.957 / 10.129 | 3.033 / 4.328 / 15.770 |
| Prophet | 2.951 / 4.021 / 15.392 | 2.971 / 4.095 / 15.480 | 2.977 / 4.097 / 15.481 |
| Extra Trees | 1.209 / 1.906 / 6.303 | 1.594 / 2.605 / 8.306 | 1.954 / 3.110 / 10.164 |
| Random Forest | 1.152 / 1.934 / 6.010 | 1.580 / 2.636 / 8.231 | 1.975 / 3.169 / 10.268 |
| XGBoost | 1.048 / 1.660 / 5.466 | 1.601 / 2.618 / 8.344 | 1.997 / 3.175 / 10.386 |
| LSTM | 2.350 / 4.001 / 12.260 | 2.260 / 3.737 / 11.776 | 2.311 / 3.825 / 12.017 |
| Transformer | 2.344 / 3.941 / 12.227 | 2.254 / 3.726 / 11.744 | 2.308 / 3.812 / 12.000 |
![Individual station MAE by family and horizon on the ten-family mask. Teal indicates the approved primary. [E13, E24]](figures/individual.png)

**Figure 9. Individual station MAE by family and horizon on the ten-family mask. Teal indicates the approved primary. [E13, E24]**

SARIMAX achieved the lowest individual hour MAE. Random Forest led the individual point MAE on day, and Extra Trees led on week. XGBoost was close to those longer-horizon alternatives. Pooled MAE favors point-rich portions of the roster. The station-rank figure allows readers to inspect variation by sensor group and objective. MAPE, R², peak timing and engineering readiness need not share the pooled MAE order. [E13, E15, E20]

## 9.2 Development, station and temporal differences

**Table 6. Development MAE / FY2025 MAE in MW on respective shared supports [E15]**

| Family | Hour | Day | Week |
| --- | --- | --- | --- |
| ETS | 0.671 / 0.780 | 3.112 / 3.744 | 3.145 / 4.210 |
| ARIMA | 0.676 / 0.941 | 3.236 / 5.077 | 4.072 / 5.446 |
| SARIMA | 1.190 / 1.961 | 1.992 / 1.949 | 2.918 / 2.963 |
| SARIMAX | 1.286 / 0.656 | 2.734 / 1.944 | 3.245 / 3.033 |
| Prophet | 2.003 / 2.951 | 2.990 / 2.971 | 2.405 / 2.977 |
| Extra Trees | 1.000 / 1.209 | 2.113 / 1.594 | 1.983 / 1.954 |
| Random Forest | 0.707 / 1.152 | 1.623 / 1.580 | 2.003 / 1.975 |
| XGBoost | 1.004 / 1.048 | 1.655 / 1.601 | 1.995 / 1.997 |
| LSTM | 1.009 / 2.350 | 1.561 / 2.260 | 3.018 / 2.311 |
| Transformer | 1.070 / 2.344 | 1.646 / 2.254 | 2.960 / 2.308 |
![Individual station MAE ranks by horizon on shared support. [E15]](figures/station.png)

**Figure 10. Individual station MAE ranks by horizon on shared support. [E15]**
![Monthly MAE grouped by forecast issue month. [E15]](figures/monthly.png)

**Figure 11. Monthly MAE grouped by forecast issue month. [E15]**
![Individual MAE by quarter-hour lead. [E15]](figures/lead.png)

**Figure 12. Individual MAE by quarter-hour lead. [E15]**

The four development issues are sparse compared with the rolling reserved period. The comparative development summary weights scoreable folds by support, and the AI freeze summary averages fold/horizon cells. They answer different questions. Individual hourly SARIMAX performed worse than ETS on the comparative development metric and better than ETS in FY2025. Study of that reversal requires further unseen issues. Inspect station relative MAE with the station denominator in mind. The monthly group is issue month, and a lead profile measures the average error at each fixed step across its eligible panel. Both can expose changes hidden by a pooled result. [E12–E15, E20]

## 9.3 Baselines and peak behavior

**Table 7. Approved models’ individual MAE improvement on the separate matched-baseline mask (%) [E20]**

| Horizon | Family | Persistence | Daily naïve | Weekly naïve |
| --- | --- | --- | --- | --- |
| 4 | SARIMAX | 35.24 | 64.96 | 73.04 |
| 96 | XGBoost | 69.03 | 16.29 | 31.27 |
| 672 | XGBoost | 63.52 | 22.63 | 13.60 |
![Peak and off-peak point MAE by model and target time. [E15]](figures/peak.png)

**Figure 13. Peak and off-peak point MAE by model and target time. [E15]**

The baseline panel intersects actual and forecast availability for all 13 members. Its MAEs can differ from the ten-family panel even when the method is identical. The peak/off-peak analysis uses target-clock 16:00 to before 22:00. This definition is an evaluation band. Complete-path peak metrics instead examine maxima and timing anywhere in each path. The full comparison tables preserve those cohorts. [E09, E13, E15]

# 10 Aggregated demand forecasting

## 10.1 Bottom-up definition and scoring

Let Aₜ,ₕ be the observed combined demand and Fₜ,ₕ the forecast total at issue t, lead h.

**(10.1) Aₜ,ₕ = Σₛ yₜ,ₕ,ₛ    Fₜ,ₕ = Σₛ ŷₜ,ₕ,ₛ    Fₜ,ₕ − Aₜ,ₕ = Σₛ eₜ,ₕ,ₛ**

Every term refers to one of the same 31 roster stations and the same timestamp. A valid observed total requires all station actuals. A valid forecast total requires all station forecasts from the evaluated family. The primary experiment uses common support for the ten families plus three baselines. No zero is substituted for an unavailable station, and no topology evidence establishes total Ausgrid network demand. [E16, E17]

**Table 8. FY2025 aggregate support and complete curves on the 13-member panel [E16, E17]**

| Steps | Issues | Possible | Observed totals | Matched points | Complete curves |
| --- | --- | --- | --- | --- | --- |
| 4 | 366 | 1,464 | 1,416 | 1,354 | 334 |
| 96 | 365 | 35,040 | 34,017 | 32,358 | 215 |
| 672 | 359 | 241,248 | 234,391 | 221,614 | 94 |
**Table 9. Aggregate FY2025 errors as MAE (MW) / RMSE (MW) / WAPE (%) [E17]**

| Family or baseline | Hour | Day | Week |
| --- | --- | --- | --- |
| ETS | 13.477 / 19.877 / 2.264 | 79.655 / 104.557 / 13.400 | 93.456 / 120.809 / 15.713 |
| ARIMA | 21.289 / 28.882 / 3.576 | 123.079 / 158.023 / 20.705 | 132.106 / 167.704 / 22.211 |
| SARIMA | 48.675 / 70.902 / 8.176 | 47.881 / 71.366 / 8.055 | 71.906 / 95.366 / 12.089 |
| SARIMAX | 12.520 / 18.578 / 2.103 | 46.201 / 64.157 / 7.772 | 73.287 / 95.449 / 12.322 |
| Prophet | 64.098 / 82.555 / 10.766 | 64.166 / 84.950 / 10.795 | 64.334 / 85.020 / 10.816 |
| Extra Trees | 28.966 / 42.105 / 4.865 | 38.772 / 58.592 / 6.523 | 50.235 / 73.791 / 8.446 |
| Random Forest | 27.024 / 40.924 / 4.539 | 38.399 / 58.875 / 6.460 | 50.929 / 74.883 / 8.563 |
| XGBoost | 22.960 / 33.628 / 3.857 | 37.905 / 58.039 / 6.377 | 50.473 / 74.261 / 8.486 |
| LSTM | 65.491 / 101.283 / 11.000 | 62.065 / 92.767 / 10.441 | 63.235 / 94.608 / 10.632 |
| Transformer | 65.348 / 99.485 / 10.976 | 61.785 / 92.313 / 10.394 | 62.892 / 94.256 / 10.574 |
| Persistence | 24.130 / 32.391 / 4.053 | 122.927 / 157.741 / 20.680 | 131.922 / 167.451 / 22.180 |
| Daily seasonal naïve | 47.429 / 72.857 / 7.966 | 46.839 / 74.111 / 7.880 | 66.124 / 98.432 / 11.117 |
| Weekly seasonal naïve | 68.811 / 103.819 / 11.558 | 63.412 / 94.430 / 10.668 | 63.887 / 95.437 / 10.741 |
![Bottom-up aggregate MAE by family and horizon on the 13-member mask. Teal indicates the approved primary. [E17, E24]](figures/aggregate.png)

**Figure 14. Bottom-up aggregate MAE by family and horizon on the 13-member mask. Teal indicates the approved primary. [E17, E24]**

Aggregate FY2025 MASE uses a fixed 44.806 MW lag-96 scale from 90,440 valid development total pairs. The normalization demand for aggregate NRMSE is 602.907 MW. Coverage percentages reference eligible actual totals. Peak calculations use complete matched paths only. The main total loses support relative to one-station evaluation, especially for complete weekly peaks. [E16, E17]

## 10.2 Error cancellation and coincident demand peaks

**(10.2) Cancellation = 100[1 − Σₜ,ₕ|Σₛeₜ,ₕ,ₛ| / Σₜ,ₕ,ₛ|eₜ,ₕ,ₛ|]**

Opposite station errors can offset, whereas common weather or behavioral shocks can create aligned errors. The Pearson correlation table describes matched station error pairs and its support includes overlapping paths. It provides diagnostic context, without independent-sample inference. Matched station-pooled and aggregate WAPE use their corresponding absolute actual-demand denominators and therefore should not be treated as the cancellation ratio. Coincident demand is the peak of the summed curve. Adding each station’s own peak can combine different timestamps and answers a different question. [E16, E17]

![Aggregate cancellation and matched station error correlation. [E17]](figures/cancellation.png)

**Figure 15. Aggregate cancellation and matched station error correlation. [E17]**
**Table 10. Approved aggregate forecast peak and coverage measures [E17]**

| Steps | Family | Peak MAE (MW) | Timing MAE (h) | Underprediction (%) | Common coverage (%) |
| --- | --- | --- | --- | --- | --- |
| 4 | SARIMAX | 12.59 | 0.13 | 43.41 | 95.62 |
| 96 | XGBoost | 53.52 | 1.88 | 57.21 | 95.12 |
| 672 | XGBoost | 132.64 | 55.09 | 78.72 | 94.55 |
![Coincident aggregate peak magnitude and timing measures. [E16]](figures/aggregatepeaks.png)

**Figure 16. Coincident aggregate peak magnitude and timing measures. [E16]**

SARIMAX led aggregate hour MAE, XGBoost led aggregate day MAE, and Extra Trees led aggregate week MAE. XGBoost’s weekly curve had 50.473 MW MAE but peaks were assessed on only 94 complete curves. Its peak magnitude MAE was 132.645 MW, timing MAE was 55.088 h, and underprediction frequency was about 78.7%. Weekly seasonal naïve had lower peak magnitude MAE, about 113.01 MW, with higher whole-curve MAE. This supports a weekly planning curve and identifies a capacity-alert limitation. [E16, E20]

# 11 Computational performance

The standardised benchmark used the same Windows 11 CPU host for all ten families. The recorded machine used an Intel Core i7-8665U with eight logical processors, about 7.81 GiB RAM and Python 3.12.14. The preserved benchmark uses one family at a time and one numerical thread. It measures all 31 stations using the same three archived issues. Two warm-ups and twelve repeats per issue give 36 warm timings for each family/horizon. AI timings include feature construction. Statistical timing includes updating from the preceding issue, then forecasting. The neural families compute the full 672-step decoder for shorter outputs. [E18]

**Table 11. Standardised 31-station warm median / P95 in ms and deployment size [E18]**

| Family | Hour | Day | Week | Fit files (bytes) |
| --- | --- | --- | --- | --- |
| ETS | 3.4 / 4.0 | 3.9 / 4.5 | 5.4 / 6.7 | 932,650 |
| ARIMA | 4.9 / 6.2 | 25.3 / 32.5 | 154.2 / 166.3 | 777,030 |
| SARIMA | 4.5 / 6.0 | 25.9 / 28.7 | 156.5 / 181.0 | 853,036 |
| SARIMAX | 58.5 / 67.6 | 84.1 / 102.0 | 252.4 / 331.6 | 871,335 |
| Prophet | 1,173.5 / 1,269.8 | 1,261.9 / 1,557.6 | 1,283.9 / 1,375.2 | 1,011,116 |
| Extra Trees | 116.7 / 141.2 | 138.0 / 200.2 | 279.6 / 373.3 | 4,552,215 |
| Random Forest | 122.5 / 142.7 | 135.9 / 202.1 | 249.1 / 331.1 | 2,422,609 |
| XGBoost | 114.0 / 146.2 | 144.4 / 181.1 | 286.2 / 350.8 | 383,928 |
| LSTM | 103.3 / 110.5 | 106.7 / 155.3 | 103.8 / 117.6 | 124,050 |
| Transformer | 104.6 / 110.6 | 103.5 / 110.1 | 102.1 / 109.5 | 126,710 |
![Standardised warm CPU inference for 31 stations. [E18]](figures/runtime.png)

**Figure 17. Standardised warm CPU inference for 31 stations. [E18]**

A fresh-process weekly request includes interpreter and framework startup, fixture input, loading and statistical replay from the fitted endpoint where applicable. First artifact load and later loads are separate measures. Peak working set includes resident process components and is a high-water bound on the measured process. CPU utilization is process CPU time relative to elapsed time on one logical core. Deployment bytes include parameters, states and metadata needed for the family. Network, database and dashboard drawing time were outside the benchmark. The archive wrapper may replay from the April endpoint on each call, while measured warm statistical inference starts from a checkpoint at the preceding issue. Neither timing is a live service guarantee. [E18, E24]

**Table 12. First loading, fresh process and request-phase peak RAM [E18]**

| Family | First load (ms) | Fresh process to week (ms) | Peak RAM (MiB) | Week CPU (%) |
| --- | --- | --- | --- | --- |
| ETS | 90.4 | 10,179.7 | 203.9 | 107.1 |
| ARIMA | 87.3 | 14,277.0 | 232.3 | 97.5 |
| SARIMA | 90.7 | 7,495.8 | 194.4 | 98.6 |
| SARIMAX | 119.9 | 7,507.5 | 200.3 | 98.4 |
| Prophet | 9,926.9 | 17,768.1 | 194.2 | 98.5 |
| Extra Trees | 4,983.9 | 8,051.6 | 200.3 | 98.1 |
| Random Forest | 4,196.9 | 7,224.7 | 195.6 | 98.3 |
| XGBoost | 4,036.9 | 7,264.7 | 183.7 | 98.1 |
| LSTM | 5,989.7 | 8,755.3 | 250.0 | 99.7 |
| Transformer | 6,086.3 | 8,701.1 | 250.1 | 99.8 |

**Table 13. Original statistical station-median and global AI fit seconds [E08, E12]**

| Statistical | Seconds per station | AI | Seconds per global fit |
| --- | --- | --- | --- |
| ETS | 0.532 | Extra Trees | 105.705 |
| ARIMA | 0.045 | Random Forest | 102.519 |
| SARIMA | 0.107 | XGBoost | 9.951 |
| SARIMAX | 0.952 | LSTM | 30.343 |
| Prophet | 1.261 | Transformer | 42.421 |

**Table 14. Actual AI final fit sample counts [E12]**

| Family | Origin-station pairs | Observed target samples | Rounds |
| --- | --- | --- | --- |
| Extra Trees | 9,000 | 139,821 | 32 |
| Random Forest | 9,000 | 139,821 | 24 |
| XGBoost | 9,000 | 139,821 | 136 |
| LSTM | 9,000 | 5,863,085 | 4 |
| Transformer | 9,000 | 5,863,085 | 6 |

AI training times measure global fits. Statistical logs measure station-specific fits, with a station median shown here. Their data volumes, fitter workloads and threads differ, so the training-time columns are descriptive rather than a standardised fit benchmark. The archived environment manifests document software differences and artifact compatibility. [E08, E12, E18]

# 12 Statistical significance

Let Dₒ be the sum of paired loss differences at issue o and Nₒ its common point count. For a pair A and B, the pooled effect estimate is ΣDₒ/ΣNₒ, where a negative result favors A. Differences use absolute and squared errors and preserve stations and leads within the origin cluster. Points shared by overlapping forecasts stay dependent across successive issues. [E19, R9]

Primary inference uses 19,999 noncircular moving-block resamples with 14 consecutive issue positions. Block lengths 7 and 28 test sensitivity. The final sampled block is truncated to the issue count. The centered bootstrap resamples numerator and denominator together. Blocks follow issue order on a variable clock, so fourteen issue positions are approximate elapsed-time coverage. Pointwise 95% intervals and two-sided adjusted tests are different summaries. Holm correction controls 270 hypotheses across 45 pairs, three horizons and two losses per method and block setting. [E19, R10]

The secondary Diebold–Mariano-style calculation uses a Bartlett heteroskedasticity- and autocorrelation-consistent estimate on the pooled ratio influence series. Its weak-dependence and approximate stability assumptions can fail under shifts or variable issue timing. A fixed-lead small-sample correction is inappropriate for mixed leads. Use this as a sensitivity analysis. The 0.10 MW absolute-loss band is illustrative, not an approved engineering tolerance. Effect sizes, confidence intervals and the practical cost of misses should inform decisions. Nonsignificance does not establish equivalence. [E19]

![Pointwise paired MAE intervals under the primary moving-block analysis. [E19]](figures/significance.png)

**Figure 18. Pointwise paired MAE intervals under the primary moving-block analysis. [E19]**
**Table 15. Primary-minus-alternative paired MAE differences in MW with pointwise intervals [E19, E21]**

| Scope | Steps | Contrast | Δ MAE | 95% interval | Holm p |
| --- | --- | --- | --- | --- | --- |
| Station | 4 | SARIMAX − ETS | -0.123 | [-0.153, -0.093] | 0.0135 |
| Aggregate | 4 | SARIMAX − ETS | -0.957 | [-2.044, 0.165] | 1.0000 |
| Station | 96 | XGBoost − Random Forest | 0.022 | [-0.004, 0.046] | 1.0000 |
| Aggregate | 96 | XGBoost − Random Forest | -0.494 | [-1.500, 0.488] | 1.0000 |
| Station | 672 | XGBoost − Extra Trees | 0.043 | [0.008, 0.077] | 0.3687 |
| Aggregate | 672 | XGBoost − Extra Trees | 0.237 | [-1.127, 1.575] | 1.0000 |

The aggregate assessment reruns paired analysis on complete-aggregate observed points with the common 13-member mask, not on station-level clusters multiplied by the roster size. It has its own correction across 78 pairs × three horizons for each block setting. Differences against the approved alternatives remain uncertain at aggregate level. [E20, E21]

# 13 Engineering model selection

## 13.1 Exploratory criteria

The engineering matrix was defined after FY2025 scores were available. It weighs accuracy 30%, reliability 15%, station consistency 15%, peak performance 10%, temporal consistency 10%, computational efficiency 10%, generalization proxy 5% and deployment suitability 5%. Quantitative submetrics are direction-adjusted and linearly min–max normalized within each horizon. For cost metric x, score = 100(max − x)/(max − min). Reverse direction for a benefit, and assign 50 for a tie. Average available submetrics as specified by the scoring rules. Deployment suitability was left for human judgement and the measurable weights were conditionally renormalized. Positive validation-to-FY2025 MAE growth is the generalization proxy, with different period support and very few validation issues. [E15, E22]

![Conditional engineering ranks across defined weight scenarios. [E22]](figures/decision.png)

**Figure 19. Conditional engineering ranks across defined weight scenarios. [E22]**
**Table 16. Exploratory conditional matrix scores by horizon [E22]**

| Family | Hour | Day | Week |
| --- | --- | --- | --- |
| ETS | 84.773 | 54.350 | 48.463 |
| ARIMA | 72.473 | 20.715 | 21.055 |
| SARIMA | 52.534 | 82.318 | 69.408 |
| SARIMAX | 90.719 | 83.367 | 72.020 |
| Prophet | 25.898 | 64.716 | 67.267 |
| Extra Trees | 70.138 | 85.355 | 83.335 |
| Random Forest | 70.083 | 86.297 | 84.401 |
| XGBoost | 79.396 | 88.130 | 85.981 |
| LSTM | 27.670 | 65.715 | 74.601 |
| Transformer | 29.005 | 66.808 | 74.776 |

The weight sensitivity considers seven defined scenarios and a Dirichlet weight perturbation. The comparison holds observational support and available submetrics fixed. It cannot test unseen data or settle a subjective deployment criterion. The aggregate study has separate uncertainty, point and peak evidence. A station-consistency score cannot be applied unchanged to an aggregate output. [E20, E22]

## 13.2 Rationale for the approved architecture

**Table 17. Approved routing compared with the lowest observed MAE [E20, E24]**

| Task | Primary | Alternative | Lowest observed | Primary MAE (MW) | Alternative MAE (MW) |
| --- | --- | --- | --- | --- | --- |
| Individual next hour | SARIMAX | ETS | SARIMAX | 0.656 | 0.780 |
| Individual next day | XGBoost | Random Forest | Random Forest | 1.601 | 1.580 |
| Individual next week | XGBoost | Extra Trees | Extra Trees | 1.997 | 1.954 |
| Aggregate next hour | SARIMAX | ETS | SARIMAX | 12.520 | 13.477 |
| Aggregate next day | XGBoost | Random Forest | XGBoost | 37.905 | 38.399 |
| Aggregate next week | XGBoost | Extra Trees | Extra Trees | 50.473 | 50.235 |

SARIMAX leads the station and aggregate hour comparison against ETS, with an adjusted individual test supporting the observed advantage. ETS is faster and had the better sparse development result. XGBoost trades a small individual day MAE disadvantage against Random Forest for the lowest observed aggregate day MAE, a smaller artifact and one implementation across day and week. Extra Trees has the lowest observed week MAE on both tasks. XGBoost remains the engineering choice for its footprint, shared implementation and better observed weekly aggregate peak magnitude error than Extra Trees. The weekly seasonal baseline’s peak result prevents a claim that XGBoost is best for every peak objective. All assignments were approved for package integration after the retrospective assessment. The saved selection report records the earlier proposal status. [E20–E24]

# 14 Final forecasting architecture

![Approved model routing, alternatives and coherent outputs [E24]](figures/architecture.png)

**Figure 20. Approved model routing, alternatives and coherent outputs [E24]**
![Integration data flow with proposed dashboard bindings [E24]](figures/flow.png)

**Figure 21. Integration data flow with proposed dashboard bindings [E24]**

The engine accepts one time-aligned grid, exact supported station IDs, MW readings and an optional accepted mask. It returns issue timestamp, target timestamps, lead indices, model and selection label, station and aggregate MW arrays, per-station input availability and validity flags. It can return all approved horizons from one request. A long-lived adapter can reuse loaded model artifacts. Configuration enables only approved alternatives, and artifact integrity failure is a service error. [E24]

Tree inference requires the latest 673 aligned rows and the station metadata and scalers fitted with the estimator. Statistical models reload compatible station parameters and endpoint state plus every subsequent time tick through issue. Missing measurements remain explicit. The latest 672 intervals must contain at least 168 accepted readings for a station. One selected family predicts all participating stations for a horizon. A whole-family eligible alternative can be explicitly selected if it supplies a complete forecast. If a full fallback is unavailable and primary results are partial, eligible individual outputs may still be served. A missing station withholds the aggregate. There is no silent mix of families and no substitution of zero demand. [E24]

# 15 Dashboard integration

The portable package contains the saved 31 SARIMAX states and fits, 31 ETS states and fits, one XGBoost global estimator and one estimator each for Random Forest and Extra Trees. It includes original and portable inference code, model registry, configurable assignments, demo inputs, dependency pins and tests. The demonstration contract accepts historical CSV or a validated JSON request. ForecastAdapter.forecast_payload provides the backend Python call. Both chart views read the same output, align to target timestamps and respect nulls and validity flags. [E24]

The isolated package passed nine tests and a standalone CLI check. The comparison reproduced 208,320 archived values at two issue times across five families, with maximum absolute discrepancy 5.6843 × 10⁻¹⁴ MW. Checks verified state replay, all model families, horizons, fallbacks, artefact hashes and relative-path loading. The release verification also matched 220 AI and 2,297 statistical source inventory entries. Dependencies came from staged pinned installations. Dashboard source inspection and end-to-end acceptance remain pending. The record establishes portable retrospective inference. [E24]

Historical demo procedure and required backend mapping appear in Forecasting_Integration_Manual.md. The later dashboard test should cover timestamp alignment, late ingestion, process failure, backfill, concurrent requests and correct rendering of station/aggregate values and model labels.

# 16 Limitations and future work

The four development issues provide limited seasonal and operational diversity. Missing June targets reduce station support, and a complete aggregate rule removes many more validation rows. The rotating FY2025 issues do not demonstrate every possible quarter-hour refresh. Overlapping paths reduce effective sample size. Post-FY2025 engineering weighting and selection require independent confirmation.

Compact AI architectures, sampled histories and bounded training cost limit conclusions about model-class potential. No local weather or richer exogenous inputs were evaluated. Conditional statistical fits and Prophet’s separate SciPy solver limit direct equivalence with standard joint-likelihood or CmdStan defaults. Missing values and uncertain repeated profiles affect training and validity. Meter selection and voltage labels do not prove topological coverage. Weekly coincident peak timing and magnitude remain weak even where curve-level performance improves.

ESCOM deployment requires local accepted meter readings, confirmed topology and roster, appropriate feature scaling, local training and independent validation. Revisit chronological gaps, operating regimes, clock convention and any weather data after acquisition. Establish local acceptable curve errors and peak consequences before critical alert use. Verify live dashboard ingestion, state checkpoint/recovery, monitoring and operational acceptance on the deployment host. [E04–E12, E16, E18–E24]

# 17 Conclusion

LUMEN produced a traceable quarter-hour dataset and evaluated ten fitted forecasting families under common observed masks. The study measured individual and combined-roster outcomes, quantified uncertainty with paired clustered comparisons, and compared inference cost on a common host. SARIMAX was selected for next hour and XGBoost for next day and week. Some accuracy-only comparisons favor Random Forest or Extra Trees and remain relevant as alternatives. The portable package demonstrates reproducible historical inference for the 31 supported Ausgrid stations. Fresh evidence, local training and an accepted dashboard path remain necessary to establish live deployment performance. [E13–E24]

# Appendix A Supplementary empirical figures

![Fresh process startup and memory high-water results. [E18]](figures/runtime_startup.png)

**Figure 22. Fresh process startup and memory high-water results. [E18]**

![Monthly coincident aggregate MAE. [E16, E17]](figures/aggregate_monthly.png)

**Figure 23. Monthly coincident aggregate MAE. [E16, E17]**

![Matched weekly station residual correlations. [E17]](figures/aggregate_correlation.png)

**Figure 24. Matched weekly station residual correlations. [E17]**

![Independent and development MAE by horizon. [E15]](figures/station_development.png)

**Figure 25. Independent and development MAE by horizon. [E15]**

# Appendix B Evidence map and reconciliation

| Apparent difference | Investigation | Reporting rule |
|---|---|---|
| Individual MAE changes once baselines are included | The all-ten mask and the 13-member mask have different support. Tables shared_metrics.csv and individual_baseline_matched_panel.csv retain both. | Use the ten-family panel for headline individual error and the 13-member panel for improvement. |
| AI technical-report validation numbers differ from the comparative development summary | The AI-only summary averages available fold/horizon cells. The engineering script pools fold MAE by scored support and uses the common comparison rows. | Label the metric and fold support. Use E15 for comparative development columns. |
| Aggregate points and aggregate peak curves have different counts | The point scores include eligible observations on incomplete curves. The peak views admit all leads of the requested horizon only. | Report both counts with their denominators. |
| Lowest week MAE and recommended week model differ | Extra Trees has lower point MAE. XGBoost has favorable compactness and an observed aggregate peak advantage over Extra Trees. | Record accuracy-only winner and engineering choice separately. |
| Original runtime and common benchmark times differ | AI fit records are global. Statistical fit records are station-wise. Cold, warm and archived replay are separate timed phases. | Compare warm timing only on the common benchmark and label the environment. |
| Model selection report says proposed, while the package says approved | They describe successive stages. The user approved the model assignments before the package was generated. | Retain the assessment and approved configuration as separate records. |
| Earlier workbooks and five-fold work contain other samples and values | The canonical rebuild corrected station identities and the ten-family program used four approved origins. | Use canonical data and the ten-family studies as evidence for this report. |
| The earlier quality configuration permits short-gap filling | That configuration is legacy. The final training and reserved panels use masked inputs or family-specific state propagation. | Retain raw observations and availability intent. |
| Positive pointwise weekly station interval and adjusted Holm significance differ | The interval and corrected test answer different questions. Pointwise interval excludes zero while the Holm test for XGBoost versus Extra Trees does not reject at 5%. | Quote both and avoid declaring equivalence or unadjusted superiority. |
| The Monday example and rolling FY2025 evaluation refer to different issue schedules | The demonstration used frozen models and historical information through a supplementary issue. | Keep it outside reported FY2025 scoring. |
| Archive verification succeeds while dashboard deployment is pending | The recovered test log covers isolated inference. The separate dashboard environment and live feeds were outside that run. | Describe the package as verified for historical inference. |


Evidence IDs in brackets resolve to the evidence register. It records original absolute source locations, copied assets, cohorts and metric selectors. Published references support the theory. Reported experimental measurements come from the LUMEN evidence files.

# References

[R1] Ausgrid. Distribution zone substation data. [Source](https://www.ausgrid.com.au/about-us/about-ausgrid/research-data-sets/distribution-zone-substation-data)

[R2] Hyndman, R. J., and Athanasopoulos, G. (2021). Forecasting: Principles and Practice (3rd ed.). OTexts. [Source](https://otexts.com/fpp3/)

[R3] Taylor, S. J., and Letham, B. (2018). Forecasting at Scale. The American Statistician. Author manuscript dated 2017. [Source](https://facebook.github.io/prophet/static/prophet_paper_20170113.pdf)

[R4] Geurts, P., Ernst, D., and Wehenkel, L. (2006). Extremely randomized trees. Machine Learning, 63, 3–42. [Source](https://doi.org/10.1007/s10994-006-6226-1)

[R5] Breiman, L. (2001). Random Forests. Machine Learning, 45, 5–32. [Source](https://doi.org/10.1023/A:1010933404324)

[R6] Chen, T., and Guestrin, C. (2016). XGBoost: A Scalable Tree Boosting System. KDD. [Source](https://arxiv.org/abs/1603.02754)

[R7] Hochreiter, S., and Schmidhuber, J. (1997). Long Short-Term Memory. Neural Computation, 9(8), 1735–1780. [Source](https://people.idsia.ch/~juergen/lstm1997-2024head.pdf)

[R8] Vaswani, A., et al. (2017). Attention Is All You Need. Advances in Neural Information Processing Systems, 30. [Source](https://papers.nips.cc/paper_files/paper/2017/hash/3f5ee243547dee91fbd053c1c4a845aa-Abstract.html)

[R9] Diebold, F. X., and Mariano, R. S. (1995). Comparing Predictive Accuracy. Journal of Business & Economic Statistics, 13, 253–263. [Source](https://www.nber.org/papers/t0169)

[R10] Holm, S. (1979). A Simple Sequentially Rejective Multiple Test Procedure. Scandinavian Journal of Statistics, 6, 65–70. [Source](https://www.jstor.org/stable/4615733)
