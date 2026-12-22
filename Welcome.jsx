import React, { useEffect, useRef } from "react";
import { ArrowRight, Monitor, X } from "lucide-react";
import "./welcome.css";

const seen = "jepafish.welcome.seen";

export default function Welcome({elo}) {
  const ref = useRef(null);
  useEffect(() => {
    // Don't interrupt readers following a link to a specific figure or download.
    if (location.hash) return;
    try {
      if (localStorage.getItem(seen)) return;
    } catch { /* Storage may be disabled. */ }
    ref.current.showModal();
  }, []);
  function close() {
    ref.current.close();
    try { localStorage.setItem(seen, "1"); } catch { /* The dialog still closes. */ }
  }
  return <>
    <button className="welcome-again" onClick={() => ref.current.showModal()}
      aria-haspopup="dialog">Meet JEPAfish</button>
    <dialog className="fish-welcome" ref={ref} aria-labelledby="welcome-heading"
      onCancel={e => { e.preventDefault(); close(); }}
      onClick={e => { if (e.target === e.currentTarget) close(); }}>
      <div className="welcome-content">
        <button className="welcome-close" aria-label="Close welcome" onClick={close}>
          <X size={20} aria-hidden="true"/>
        </button>
        <div className="welcome-mascot" aria-hidden="true">
          <img src="./jepafish-320.webp" alt="" width="108" height="108"/>
        </div>
        <h2 id="welcome-heading">Hi, I’m JEPA<i>fish</i>!</h2>
        <p>I’m setting out to test experimental methods in AI, and prove how powerful a tiny engine can be.
          With just <strong>198k parameters and under 2 MB</strong>, my estimated Arena rating is <strong>{elo.toLocaleString("en-US")} Elo</strong> at 60 seconds plus 0.6 seconds per move.</p>
        <p className="welcome-contact">To collaborate, you can <a href="https://x.com/justindiamondhq" target="_blank" rel="noopener noreferrer">follow my creator on X</a>.</p>
        <button className="welcome-explore" onClick={close}>
          Explore JEPAfish <ArrowRight size={18} aria-hidden="true"/>
        </button>
        <p className="welcome-tip"><Monitor size={18} aria-hidden="true"/>
          <span>Access JEPAfish on a computer to see the board, search and neurons side by side.</span>
        </p>
      </div>
    </dialog>
  </>;
}
