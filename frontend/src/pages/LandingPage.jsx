import "../styles.css";
import "./LandingPage.css";

function LandingPage({ onEnter }) {
  return (
    <main className="lumen-landing-page">
      {/* Background */}
      <div className="lumen-landing-background"></div>
      <div className="lumen-landing-overlay"></div>

      {/* Header */}
      <header className="lumen-landing-header">
        <div className="lumen-landing-brand">
          <img
            src="/images/lumen-logo-transparent.png"
            alt="LUMEN Grid Intelligence Platform"
            className="lumen-landing-logo"
          />
        </div>

        <button
          type="button"
          className="lumen-landing-enter"
          onClick={onEnter}
        >
          <span>ENTER PLATFORM</span>
          <span className="lumen-landing-arrow">→</span>
        </button>
      </header>

      {/* Main content */}
      <section className="lumen-landing-content">
        <div className="lumen-landing-copy">
          <div className="lumen-landing-eyebrow">
            SHORT-TERM ELECTRICITY DEMAND INTELLIGENCE
          </div>

          <h1>
            Intelligence for a{" "}
            <span>Brighter Grid.</span>
          </h1>

          <p>
            LUMEN brings live electricity demand data and short-term
            forecasting together, giving operators a clearer view of the
            grid and what comes next.
          </p>
        </div>
      </section>

      {/* Value points */}
      <footer className="lumen-landing-footer">
        <div className="lumen-landing-value">
          <div className="lumen-value-icon lumen-value-live">
            <span></span>
          </div>

          <div>
            <h3>LIVE GRID DATA</h3>
            <p>Real-time demand across substations</p>
          </div>
        </div>

        <div className="lumen-landing-divider"></div>

        <div className="lumen-landing-value">
          <div className="lumen-value-icon lumen-value-forecast">
            <span></span>
            <span></span>
            <span></span>
          </div>

          <div>
            <h3>RELIABLE FORECASTS</h3>
            <p>Short-term demand intelligence</p>
          </div>
        </div>

        <div className="lumen-landing-divider"></div>

        <div className="lumen-landing-value">
          <div className="lumen-value-icon lumen-value-operations">
            <span></span>
          </div>

          <div>
            <h3>SMARTER OPERATIONS</h3>
            <p>Clearer insights for better decisions</p>
          </div>
        </div>
      </footer>
    </main>
  );
}

export default LandingPage;