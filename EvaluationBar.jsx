import React, { useState } from "react";
import { ChevronDown } from "lucide-react";
import { initialsFor, logoFor } from "./badges";
import "./evaluation-bar.css";

// Only participants with visible search telemetry are sources. The two
// reports can refer to different plies, even when displayed on one board.
export default function EvaluationBar({ names, reports, flip, children }) {
  const [preferred, setPreferred] = useState("");
  const sources = names.map((name, side) => {
    if (!name) return null;
    if (/^(White|Black|\?)$/i.test(name)) return "Player " + (side + 1);
    return names[0] === names[1] ? name + " · " + (side + 1) : name;
  });
  const available = sources.filter(Boolean);
  const source = available.includes(preferred) ? preferred
    : available.includes("JEPAfish") ? "JEPAfish" : available[0];
  const report = source ? reports?.[sources.indexOf(source)] : null;
  const mate = report?.mate;
  // Scores are already normalized to match the evaluation history. Flipping
  // the diagram moves the fill origin, never the source or the score sign.
  const score = mate == null ? report?.eval : Math.sign(mate) * 8;
  const value = mate != null ? (mate < 0 ? "−M" : "M") + Math.abs(mate)
    : score == null ? "—" : (score > 0 ? "+" : "") + score.toFixed(2);
  const stamp = score == null ? "No score"
    : report.ply != null ? "Ply " + report.ply : "Last score";
  const label = source + " · " + stamp + " · " + value;
  const logo = logoFor(source);
  return (
    <div className="evaluation-stage">
      {source && (
        <div className="meter-source">
          <label title={"Eval bar · " + label}>
            <span className="meter-caption">Eval bar</span>
            {available.length > 1 ? (
              <>
                <span className="meter-badge" aria-hidden="true">
                  {logo ? <img src={logo} alt="" /> : initialsFor(source)}
                  <i className={sources[0] === source ? "white-side" : "black-side"} />
                  <ChevronDown size={12} />
                </span>
                <select
                  aria-label="Eval bar perspective"
                  value={source}
                  onChange={(e) => setPreferred(e.target.value)}
                >
                  {available.map((name) => <option key={name}>{name}</option>)}
                </select>
              </>
            ) : <strong>{source}</strong>}
          </label>
          <span>{stamp}</span>
        </div>
      )}
      <div className="stage">
        {source && (
          <div className="meter" role="img" aria-label={label} title={label}>
            {value}
            <div>
              {score != null && (
                <i style={{
                  height: 50 + 42 * Math.tanh(score / 2) + "%",
                  alignSelf: flip ? "flex-start" : "flex-end",
                }} />
              )}
            </div>
          </div>
        )}
        {children}
      </div>
    </div>
  );
}
