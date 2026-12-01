import { useEffect, useState } from "react";
import api from "../api/api";

function SystemForecastTest() {
    const [forecast, setForecast] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    useEffect(() => {
        const fetchForecast = async () => {
            try {
                setLoading(true);
                setError("");

                const response = await api.get(
                    "/system-forecasts/latest"
                );

                setForecast(response.data);
            } catch (err) {
                console.error(
                    "Failed to load system forecast:",
                    err
                );

                setError(
                    "Unable to retrieve the latest system forecast."
                );
            } finally {
                setLoading(false);
            }
        };

        fetchForecast();
    }, []);

    if (loading) {
        return (
            <div>
                Loading system forecast...
            </div>
        );
    }

    if (error) {
        return (
            <div>
                {error}
            </div>
        );
    }

    if (!forecast) {
        return (
            <div>
                No forecast available.
            </div>
        );
    }

    return (
        <div>
            <h2>Next-Hour System Forecast</h2>

            <strong>
                {Number(
                    forecast.predicted_demand_mw
                ).toFixed(3)} MW
            </strong>

            <p>
                Forecast time:{" "}
                {new Date(
                    forecast.forecast_time
                ).toLocaleString()}
            </p>

            <p>
                Model: {forecast.model_version}
            </p>
        </div>
    );
}

export default SystemForecastTest;