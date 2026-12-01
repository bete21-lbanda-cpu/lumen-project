import { NavLink } from "react-router-dom";

function Sidebar() {
  return (
    <aside className="sidebar">
      <h2 className="logo">ESCOM</h2>

      <nav>
        <ul>

          <li>
            <NavLink to="/">📊 Dashboard</NavLink>
          </li>

          <li>
            <NavLink to="/feeders">⚡ Feeders</NavLink>
          </li>

          <li>
            <NavLink to="/forecasts">📈 Forecasts</NavLink>
          </li>

          <li>
            <NavLink to="/system-health">🖥 System Health</NavLink>
          </li>

          <li>
            <NavLink to="/settings">⚙ Settings</NavLink>
          </li>

        </ul>
      </nav>
    </aside>
  );
}

export default Sidebar;