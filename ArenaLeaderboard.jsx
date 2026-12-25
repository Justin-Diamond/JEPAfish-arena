import { withMinnows } from "./minnow.js";
import MinnowReplay from "./MinnowReplay";
import React, { useEffect, useState } from "react";
import FourLeaderboard from "./FourLeaderboard";
import { arenaName } from "./four-leaderboard";
import "./arena-progress.css";

export default function ArenaLeaderboard(props) {
  const [replay, setReplay] = useState(null);
  const [profiles, setProfiles] = useState(null);
  const [legacy, setLegacy] = useState(null);
  useEffect(()=>{
    if (props.official) return;
    const controller=new AbortController();
    fetch(import.meta.env.BASE_URL+"arena384/legacy.json",{signal:controller.signal})
      .then(r=>r.ok?r.json():null).then(setLegacy).catch(()=>{});
    return ()=>controller.abort();
  },[props.official]);
  useEffect(() => {
    if (props.official) return;
    let active = true,
      timer;
    async function update() {
      try {
        const r = await fetch(
          import.meta.env.BASE_URL + "arena384/profiles.json",
          { cache: "no-store" },
        );
        if (r.ok) {
          const next = await r.json();
          if (active) setProfiles(next);
        }
      } catch {
        /* Leave the previous verified results in place while offline. */
      }
      if (active) timer = setTimeout(update, 20000);
    }
    update();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [props.official]);
  const [status, setStatus] = useState(null);
  const [problem, fail] = useState(false);
  useEffect(() => {
    let active = true,
      timer;
    async function load() {
      try {
        const file = props.event === "long" ? "family-field.json" : "family-speed-field.json";
        const response = await fetch(
          import.meta.env.BASE_URL + "arena384/" + file,
          { cache: "no-store" },
        );
        if (!response.ok) throw Error("Unavailable standings");
        const data = await response.json();
        if (!active) return;
        setStatus(data);
        if (props.event === "long" && data.variants) {
          for(const kind of ["minnow","guppy"]) {
            const res=await fetch(import.meta.env.BASE_URL+kind+"/results.json",{cache:"no-store"});
            if(!res.ok) continue;
            const study=await res.json();
            if(active) setStatus(field=>withMinnows(field,study,kind));
          }
        }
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
      {replay && <MinnowReplay id={replay} close={()=>setReplay(null)} />}
      <FourLeaderboard
        event={props.event}
        data={status}
        showExperiments={!props.official}
        profiles={profiles}
        legacy={legacy}
        filterGames={id=>/^(minnow|guppy)-/.test(String(id)) ? setReplay(String(id)) : props.filterGames(id)}
      />
    </>
  );
}
