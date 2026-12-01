"""
Final LSTM 2025 Visualization

Creates:
1. Actual vs Predicted Demand
2. Forecast Error Distribution
3. MAPE by Forecast Hour

This script only creates visualizations.
It does NOT train or modify the model or database.
"""

from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent

INPUT_FILE = (
    PROJECT_DIR
    / "forecasting"
    / "results"
    / "final_lstm_2025_predictions.csv"
)

OUTPUT_DIR = (
    PROJECT_DIR
    / "forecasting"
    / "results"
)


# ============================================================
# MAIN
# ============================================================

def main():

    print()
    print("=" * 70)
    print("FINAL LSTM 2025 VISUALIZATION")
    print("=" * 70)

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Prediction file not found:\n{INPUT_FILE}"
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # --------------------------------------------------------
    # Load prediction results
    # --------------------------------------------------------

    df = pd.read_csv(INPUT_FILE)

    df["forecast_time"] = pd.to_datetime(
        df["forecast_time"]
    )

    df["actual_demand_mw"] = pd.to_numeric(
        df["actual_demand_mw"]
    )

    df["predicted_demand_mw"] = pd.to_numeric(
        df["predicted_demand_mw"]
    )

    df = (
        df
        .sort_values("forecast_time")
        .reset_index(drop=True)
    )

    # --------------------------------------------------------
    # Calculate errors
    # --------------------------------------------------------

    df["error_mw"] = (
        df["actual_demand_mw"]
        - df["predicted_demand_mw"]
    )

    df["absolute_error_mw"] = (
        df["error_mw"].abs()
    )

    df["ape_percent"] = (
        df["absolute_error_mw"]
        / df["actual_demand_mw"].abs()
        * 100
    )

    print(
        f"Forecasts available for plotting: {len(df):,}"
    )

    # ========================================================
    # FIGURE 1
    # ACTUAL VS PREDICTED
    # ========================================================

    print()
    print("Creating Figure 1...")

    # Create copies specifically for plotting.
    # Missing periods are represented by NaN so that
    # Matplotlib breaks the line instead of connecting
    # unrelated observations.

    plot_df = df[
        [
            "forecast_time",
            "actual_demand_mw",
            "predicted_demand_mw",
        ]
    ].copy()

    plot_df = plot_df.set_index(
        "forecast_time"
    )

    # Reindex to a complete hourly timeline.
    # Missing forecast periods therefore become NaN.
    complete_index = pd.date_range(
        start=plot_df.index.min(),
        end=plot_df.index.max(),
        freq="1h"
    )

    plot_df = plot_df.reindex(
        complete_index
    )

    fig, ax = plt.subplots(
        figsize=(14, 6)
    )

    ax.plot(
        plot_df.index,
        plot_df["actual_demand_mw"],
        label="Actual Demand",
        linewidth=1.2,
    )

    ax.plot(
        plot_df.index,
        plot_df["predicted_demand_mw"],
        label="LSTM Predicted Demand",
        linewidth=1.2,
    )

    ax.set_title(
        "Final LSTM Test: Actual vs Predicted System Demand (2025)"
    )

    ax.set_xlabel(
        "Time"
    )

    ax.set_ylabel(
        "System Demand (MW)"
    )

    ax.legend()

    ax.grid(
        True,
        alpha=0.25
    )

    fig.autofmt_xdate()

    fig.tight_layout()

    figure1 = (
        OUTPUT_DIR
        / "final_lstm_2025_actual_vs_predicted.png"
    )

    fig.savefig(
        figure1,
        dpi=300,
        bbox_inches="tight"
    )

    plt.close(fig)

    print(
        f"Saved: {figure1}"
    )

    # ========================================================
    # FIGURE 2
    # ERROR DISTRIBUTION
    # ========================================================

    print()
    print("Creating Figure 2...")

    fig, ax = plt.subplots(
        figsize=(10, 6)
    )

    ax.hist(
        df["error_mw"],
        bins=40,
        edgecolor="black",
    )

    ax.axvline(
        0,
        linestyle="--",
        linewidth=1.2
    )

    ax.set_title(
        "Distribution of LSTM Forecast Errors (2025)"
    )

    ax.set_xlabel(
        "Forecast Error: Actual − Predicted (MW)"
    )

    ax.set_ylabel(
        "Number of Forecasts"
    )

    ax.grid(
        True,
        axis="y",
        alpha=0.25
    )

    fig.tight_layout()

    figure2 = (
        OUTPUT_DIR
        / "final_lstm_2025_error_distribution.png"
    )

    fig.savefig(
        figure2,
        dpi=300,
        bbox_inches="tight"
    )

    plt.close(fig)

    print(
        f"Saved: {figure2}"
    )

    # ========================================================
    # FIGURE 3
    # MAPE BY FORECAST HOUR
    # ========================================================

    print()
    print("Creating Figure 3...")

    df["forecast_hour"] = (
        df["forecast_time"].dt.hour
    )

    hourly_mape = (
        df
        .groupby("forecast_hour")["ape_percent"]
        .mean()
        .reindex(range(24))
    )

    fig, ax = plt.subplots(
        figsize=(11, 6)
    )

    ax.plot(
        hourly_mape.index,
        hourly_mape.values,
        marker="o",
        linewidth=1.5,
    )

    ax.set_title(
        "LSTM MAPE by Forecast Hour (2025)"
    )

    ax.set_xlabel(
        "Forecast Hour"
    )

    ax.set_ylabel(
        "MAPE (%)"
    )

    ax.set_xticks(
        range(24)
    )

    ax.grid(
        True,
        alpha=0.25
    )

    fig.tight_layout()

    figure3 = (
        OUTPUT_DIR
        / "final_lstm_2025_hourly_mape.png"
    )

    fig.savefig(
        figure3,
        dpi=300,
        bbox_inches="tight"
    )

    plt.close(fig)

    print(
        f"Saved: {figure3}"
    )

    # ========================================================
    # SAVE HOURLY MAPE DATA
    # ========================================================

    hourly_file = (
        OUTPUT_DIR
        / "final_lstm_2025_hourly_mape.csv"
    )

    hourly_output = pd.DataFrame(
        {
            "forecast_hour": hourly_mape.index,
            "mape_percent": hourly_mape.values,
        }
    )

    hourly_output.to_csv(
        hourly_file,
        index=False
    )

    print(
        f"Saved: {hourly_file}"
    )

    # ========================================================
    # SUMMARY
    # ========================================================

    print()
    print("=" * 70)
    print("VISUALIZATION COMPLETE")
    print("=" * 70)

    print()
    print("Created:")

    print(
        "1.",
        figure1
    )

    print(
        "2.",
        figure2
    )

    print(
        "3.",
        figure3
    )

    print()


if __name__ == "__main__":
    main()