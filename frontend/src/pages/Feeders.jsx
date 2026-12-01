const feeders = [
  {
    feeder: "FDR-01",
    voltage: "132 kV",
    substation: "Kanengo",
    source: "OCR",
    status: "Active",
  },
  {
    feeder: "FDR-02",
    voltage: "66 kV",
    substation: "Nkula",
    source: "SCADA",
    status: "Active",
  },
  {
    feeder: "FDR-03",
    voltage: "33 kV",
    substation: "Golomoti",
    source: "OCR",
    status: "Active",
  },
];

function Feeders() {
  return (
    <div style={{ padding: "20px" }}>
      <h2>Feeders</h2>

      <div
        style={{
          marginTop: "20px",
          marginBottom: "20px",
          display: "flex",
          justifyContent: "space-between",
        }}
      >
        <input
          placeholder="Search feeder..."
          style={{
            padding: "10px",
            width: "250px",
          }}
        />

        <button
          style={{
            padding: "10px 18px",
            background: "#2563eb",
            color: "white",
            border: "none",
            borderRadius: "5px",
            cursor: "pointer",
          }}
        >
          + Add Feeder
        </button>
      </div>

      <table
        style={{
          width: "100%",
          borderCollapse: "collapse",
          background: "white",
          boxShadow: "0 2px 8px rgba(0,0,0,0.1)",
        }}
      >
        <thead>
          <tr style={{ background: "#f3f4f6" }}>
            <th style={headerStyle}>Feeder</th>
            <th style={headerStyle}>Voltage</th>
            <th style={headerStyle}>Substation</th>
            <th style={headerStyle}>Source</th>
            <th style={headerStyle}>Status</th>
            <th style={headerStyle}>Action</th>
          </tr>
        </thead>

        <tbody>
          {feeders.map((feeder, index) => (
            <tr key={index}>
              <td style={cellStyle}>{feeder.feeder}</td>
              <td style={cellStyle}>{feeder.voltage}</td>
              <td style={cellStyle}>{feeder.substation}</td>
              <td style={cellStyle}>{feeder.source}</td>
              <td style={cellStyle}>{feeder.status}</td>
              <td style={cellStyle}>
                <button>View</button>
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

export default Feeders;