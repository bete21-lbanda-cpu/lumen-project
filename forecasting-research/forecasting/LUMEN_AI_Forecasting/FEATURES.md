# Forecast feature specification

An issue occurs after the reading at its timestamp is available. A lead of 1 is 15 minutes after the issue. Each station is identified by the name in the model metadata. The canonical archives represent timestamps on a timezone-naive grid. Values are MW and station scaling is the median absolute observed demand in the development fitting window.

## Tree model input order

1. Scaled demand at issue and lags 1, 2, 4, 8, 16, 24, 48, 96, 192 and 672. The next eleven fields are availability indicators in the same order.
2. For each trailing window of 4, 16, 96 and 672 steps, the scaled mean, standard deviation, minimum, maximum and observed fraction. Each window ends at the issue.
3. Demand change over 1 and 4 steps with two availability indicators.
4. Ten issue calendar values, then ten target calendar values. For both timestamps the order is sine and cosine of time of day, weekday, month and day of year, then the weekend indicator and minute within the hour divided by 45.
5. Lead divided by 672, normalized log lead, historical daily-aligned demand, historical weekly-aligned demand and their two availability indicators.
6. A 31-column station indicator in model metadata order.

The daily-aligned reading is selected from the latest available daily cycle for that lead. The weekly-aligned reading is exactly 672 steps before the target. For all leads the two indices are at or before the issue. Missing demand features are zero in scaled units with their masks set to unavailable. Rolling statistics use observed values only.

## Neural model inputs

Each history token contains eight scaled readings in time order, eight corresponding availability bits, and four sine and cosine values for time of day and weekday at the token endpoint. Variants use 12 tokens for one day and 84 tokens for one week. The network adds a learned position to each token and appends a learned station embedding to the encoded history. A direct decoder emits 672 residual estimates and combines them with the target calendar features and lead.

The residual reference prefers observed values from the corresponding time of the last week, then the last day profile, then the observed trailing day mean. If none of those is available the reference is zero in scaled space. This reference is an input to the forecast, with no filling of the input series or observed targets.

## Eligibility

A forecast for a station needs at least 168 of the preceding 672 quarter-hour readings available. The development fit view applies the existing quarantine registry. The original observed targets are used to score predictions. A missing evaluation target remains missing.

