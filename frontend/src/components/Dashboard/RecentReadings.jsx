import { useEffect, useState } from "react";

function RecentReadings() {
  const [readings, setReadings] = useState([]);

  useEffect(() => {
    fetch("http://127.0.0.1:8000/demand-readings/")
      .then((response) => response.json())
      .then((data) => {
        setReadings(data);
      })
      .catch((error) => {
        console.error("Error loading demand readings:", error);
      });
  }, []);

  return (
    <div
      style={{
        background: "white",
        marginTop: "30px",
        padding: "20px",
        borderRadius: "10px",
        boxShadow: "0 2px 8px rgba(0,0,0,0.1)",
      }}
    >
      <h3>Recent Demand Readings</h3>

      <table
        style={{
          width: "100%",
          borderCollapse: "collapse",
          marginTop: "20px",
        }}
      >
        <thead>
          <tr style={{ background: "#f3f4f6" }}>
            <th style={headerStyle}>Feeder</th>
            <th style={headerStyle}>Demand</th>
            <th style={headerStyle}>Source</th>
            <th style={headerStyle}>Time</th>
          </tr>
        </thead>

        <tbody>
          {readings.map((reading) => (
            <tr key={reading.reading_id}>
              <td style={cellStyle}>
                {reading.feeder_id}
              </td>

              <td style={cellStyle}>
                {reading.demand_mw} MW
              </td>

              <td style={cellStyle}>
                {reading.source}
              </td>

              <td style={cellStyle}>
                {reading.timestamp}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const headerStyle = {
  padding: "12px",
  textAlign: "left",
};

const cellStyle = {
  padding: "12px",
  borderBottom: "1px solid #eee",
};

export default RecentReadings;