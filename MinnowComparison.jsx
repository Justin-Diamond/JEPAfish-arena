import React from "react";
import "./minnow.css";

const base = import.meta.env.BASE_URL + "minnow/";
const record = ({ w, d, l }) => [w, d, l].join("–");
const interval = ([estimate, lo, hi]) =>
  `${Math.round(estimate)} (${Math.round(lo)} to ${Math.round(hi)})`;

export default function MinnowComparison({ data }) {
  return (
    <section className="minnow-card" aria-label="Minnow comparison">
      <h3>Minnow · provisional CCI-aligned Elo</h3>
      <p>
        9,253 parameters · 20,000 training games · 12 latent units per side ·
        37,812 bytes per network · 60 + 0.6
      </p>
      {!data ? (
        <p>{data === null ? "Loading results…" : "Results unavailable."}</p>
      ) : (
        <>
          <div className="minnow-pair">
            {data.players.map((p, i) => (
              <div key={p.name}>
                <b>{i === 0 ? "JEPAminnow" : "NNUE Minnow Benchmark"}</b>
                <strong>{interval(p.elo)}</strong>
                {record(p)} W–D–L ·{" "}
                <a href={base + p.name + ".nnue"} download>
                  Weights
                </a>
              </div>
            ))}
          </div>
          <p>
            JEPAminnow vs its benchmark · {record(data.matches[0])} W–D–L · Elo
            difference across all matches {interval(data.gap)}.
          </p>
          <p>
            Each model played 1,800 games. A separate fit includes 136 existing external matches and aligns five references to CCI E1 LTC.
            Intervals cover 95% of opening resamples. These games do not change
            main ratings or records.
          </p>
          <details>
            <summary>
              External results · wins, draws and losses per 100 games
            </summary>
            <div style={{ overflowX: "auto" }}>
              <table>
                <thead>
                  <tr>
                    <th>Opponent</th>
                    <th>JEPAminnow</th>
                    <th>NNUE Minnow</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.keys(data.fixed).map((name) => (
                    <tr key={name}>
                      <th scope="row">{name}</th>
                      {data.players.map((p) => (
                        <td key={p.name}>
                          {record(
                            data.matches.find(
                              (m) => m.player === p.name && m.opponent === name,
                            ),
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
      <p>
        <a href={base + "JEPAminnow.pdf"}>Minnows and Guppies</a> ·{" "}
        <a href={base + "Supplement.pdf"}>Charts</a> ·{" "}
        <a href={base + "study-data.zip"} download>
          Study data
        </a>{" "}
        ·{" "}
        <a href={base + "Minnow-Linux.zip"} download>
          Linux UCI pair
        </a>{" "}
        ·{" "}
        <a href={base + "games.pgn.gz"} download>
          3,500 games (PGN.gz)
        </a>
      </p>
    </section>
  );
}
