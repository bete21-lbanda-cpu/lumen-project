const systems = [
  {
    name: "Backend API",
    status: "Online",
    color: "#22c55e",
  },
  {
    name: "PostgreSQL",
    status: "Online",
    color: "#22c55e",
  },
  {
    name: "OCR Camera",
    status: "Pending",
    color: "#f59e0b",
  },
  {
    name: "Forecast Engine",
    status: "Pending",
    color: "#f59e0b",
  },
  {
    name: "SCADA Integration",
    status: "Pending",
    color: "#f59e0b",
  },
];

function SystemStatus() {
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
      <h3>System Status</h3>

      {systems.map((system, index) => (
        <div
          key={index}
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            padding: "12px 0",
            borderBottom:
              index !== systems.length - 1 ? "1px solid #eee" : "none",
          }}
        >
          <span>{system.name}</span>

          <span
            style={{
              color: system.color,
              fontWeight: "bold",
            }}
          >
            ● {system.status}
          </span>
        </div>
      ))}
    </div>
  );
}

export default SystemStatus;