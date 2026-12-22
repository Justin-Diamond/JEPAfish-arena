import React, { useEffect, useState } from "react";
import FourLeaderboard from "./FourLeaderboard";
import { arenaName } from "./four-leaderboard";
import "./arena-progress.css";

export default function ArenaLeaderboard(props) {
  const [status, setStatus] = useState(null);
  const [problem, fail] = useState(false);
  useEffect(() => {
    let active = true,
      timer;
    async function load() {
      try {
        const file = props.event === "long" ? "rated-field.json" : "rated-speed-field.json";
        const response = await fetch(
          import.meta.env.BASE_URL + "arena384/" + file,
          { cache: "no-store" },
        );
        if (!response.ok) throw Error("Unavailable standings");
        const data = await response.json();
        if (!active) return;
        setStatus(data);
        fail(false);
        if (data.dashboardComplete) return;
      } catch {
        if (active) fail(true);
      }
      if (active) timer = setTimeout(load, 20000);
    }
    load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [props.event]);
  return (
    <>
      {problem && (
        <small className="arena-offline" role="status">
          Results are temporarily unavailable. Retrying…
        </small>
      )}
      {status && !status.dashboardComplete && status.training.some((entry) => entry.state !== "Trained") && (
        <div className="training-strip" aria-label="Million-game training">
          {status.training.map((entry, index) => {
            const item =
              entry.state === "Training" &&
              status.training
                .slice(0, index)
                .some((x) => x.state !== "Trained")
                ? { ...entry, state: "Queued" }
                : entry;
            return (
              <div key={item.name}>
                <strong>{arenaName(item.name)}</strong>
                <span>
                  {item.state}
                  {item.state === "Training"
                    ? " · " + item.epochs + "/" + item.total + " epochs"
                    : ""}
                </span>
                <progress
                  max={item.total}
                  value={item.epochs}
                  aria-label={arenaName(item.name) + " training progress"}
                />
              </div>
            );
          })}
        </div>
      )}
      <FourLeaderboard
        event={props.event}
        data={status}
        showExperiments={false}
        filterGames={props.filterGames}
      />
    </>
  );
}
