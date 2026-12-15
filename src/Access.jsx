import React, { useState } from "react";
import { ShieldCheck, ArrowRight, MapPin, CheckCircle2 } from "lucide-react";
import { demo, login, signUp, verify } from "./auth";
export function Logo() {
  return (
    <span className="logo">
      <span>
        <ShieldCheck size={24} />
      </span>
      DuskGuard
    </span>
  );
}
export default function Access({ done }) {
  const [screen, set] = useState("home"),
    [email, mail] = useState(""),
    [error, fail] = useState(""),
    [loading, busy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const val = e.currentTarget.elements.valueInput.value;
    busy(true);
    fail("");
    try {
      if (screen === "Register") {
        await signUp(email, val);
        set("Verify");
      } else if (screen === "Verify") {
        await verify(email, val);
        set("Sign in");
      } else if (await login(email, val, screen === "New password")) done();
      else set("New password");
    } catch (err) {
      fail(err.message);
    } finally {
      busy(false);
    }
  }
  return (
    <main className="landing">
      <Logo />
      <div className="hero">
        <div>
          {screen === "home" ? (
            <>
              <small>PERSONAL WALKING ESCORT</small>
              <h1>
                Don’t just track the journey. <em>Protect it.</em>
              </h1>
              <p>
                Compare walking routes, share your progress and set a check-in
                with people you trust.
              </p>
              <div className="row">
                {demo ? (
                  <button className="primary" onClick={done}>
                    Try the simulator <ArrowRight />
                  </button>
                ) : (
                  <>
                    <button className="primary" onClick={() => set("Register")}>
                      Create account <ArrowRight />
                    </button>
                    <button onClick={() => set("Sign in")}>Sign in</button>
                  </>
                )}
              </div>
            </>
          ) : (
            <form onSubmit={submit} className="stack">
              <h2>{screen}</h2>
              <label>
                Email address
                <input
                  type="email"
                  required
                  readOnly={screen === "New password"}
                  value={email}
                  onChange={(e) => mail(e.target.value)}
                />
              </label>
              <label>
                {screen === "Verify"
                  ? "Confirmation code from your email"
                  : "Password"}
                <input
                  key={screen}
                  type={screen === "Verify" ? "text" : "password"}
                  name="valueInput"
                  required
                />
              </label>
              {["Register", "New password"].includes(screen) && (
                <p>
                  Use 12+ characters with upper and lower case, a number and a
                  symbol.
                </p>
              )}
              {error && <p role="alert">{error}</p>}
              <button className="primary" disabled={loading}>
                Continue <ArrowRight />
              </button>
              <button
                type="button"
                onClick={() => {
                  set(screen === "Sign in" ? "Register" : "Sign in");
                  fail("");
                }}
              >
                {screen === "Sign in" ? "Create account" : "Back to sign in"}
              </button>
              {screen === "Register" && (
                <button type="button" onClick={() => set("Verify")}>
                  I already have a code
                </button>
              )}
            </form>
          )}
        </div>
        <div className="art" aria-hidden="true">
          <svg viewBox="0 0 450 480" fill="none">
            <g stroke="#ffffff28" strokeWidth="8">
              <path d="M0 60L395 480M135 0L450 321M15 480L450 45M0 308L308 0M258 480L450 288M0 380L100 480" />
              <path strokeWidth="28" d="M70 0L450 380M0 440L440 0" />
            </g>
            <path
              d="M98 335L198 235L258 295L390 163L315 88"
              stroke="white"
              strokeWidth="17"
              strokeLinejoin="round"
              strokeLinecap="round"
            />
            <path
              d="M98 335L198 235L258 295L390 163L315 88"
              stroke="#61e3cd"
              strokeWidth="9"
              strokeLinejoin="round"
              strokeLinecap="round"
            />
            <circle
              cx="98"
              cy="335"
              r="16"
              fill="#5145df"
              stroke="white"
              strokeWidth="6"
            />
          </svg>
          <MapPin size={52} />
          <span>
            <CheckCircle2 /> Safe arrival confirmed
          </span>
        </div>
      </div>
      <p>
        A safety aid for everyday walks. In an emergency, contact local
        emergency services.
      </p>
    </main>
  );
}
