function StatCard({ title, value, color }) {
  return (
    <div
      style={{
        background: "white",
        padding: "20px",
        borderRadius: "10px",
        borderLeft: `6px solid ${color}`,
        boxShadow: "0 2px 8px rgba(0,0,0,0.1)",
      }}
    >
      <h3 style={{ color: "#666", fontSize: "16px" }}>{title}</h3>

      <h1
        style={{
          marginTop: "10px",
          color: "#1f2937",
        }}
      >
        {value}
      </h1>
    </div>
  );
}

export default StatCard;