import React, { useEffect, useRef } from "react";
import { ArrowRight, Monitor, Phone, X } from "lucide-react";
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
      aria-haspopup="dialog">Meet Justin</button>
    <dialog className="fish-welcome" ref={ref} aria-labelledby="welcome-heading"
      onCancel={e => { e.preventDefault(); close(); }}
      onClick={e => { if (e.target === e.currentTarget) close(); }}>
      <div className="welcome-content">
        <button className="welcome-close" aria-label="Close welcome" onClick={close}>
          <X size={20} aria-hidden="true"/>
        </button>
        <div className="welcome-mascot" aria-hidden="true">
          <span>✦</span><img src="./jepafish-320.webp" alt="" width="108" height="108"/><span>✦</span>
        </div>
        <h2 id="welcome-heading">Welcome to JEPA<i>fish</i>!</h2>
        <p>Hi, I’m <strong>Justin Diamond</strong>, a 2,100-rated chess player and AI engineer.
          Lately I’ve been hooked on JEPA and tiny chess engines like TinyPawn.</p>
        <p>I built JEPAfish to see how strong a tiny engine can get.
          With just <strong>197,633 parameters</strong>, it reached <strong>{elo.toLocaleString("en-US")} Elo</strong> in my Arena.</p>
        <div className="welcome-links">
          <a href="https://x.com/justindiamondhq" target="_blank" rel="noopener noreferrer">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M1.5 1.75h6.3l5.46 7.29 6.35-7.29h2.38l-7.63 8.73 8.35 11.77h-6.22l-6.01-8.36-7.21 8.36H.9l8.5-9.82zm3.2 1.6 12.62 17.3h2.26L6.99 3.35z"/>
            </svg>Follow me on X
          </a>
          <a href="tel:+15165261021"><Phone size={15} aria-hidden="true"/>516-526-1021</a>
        </div>
        <button className="welcome-explore" onClick={close}>
          Explore JEPAfish <ArrowRight size={18} aria-hidden="true"/>
        </button>
        <p className="welcome-tip"><Monitor size={18} aria-hidden="true"/>
          <span>For a side-by-side view of the board, search and neurons, try JEPAfish on a computer.</span>
        </p>
      </div>
    </dialog>
  </>;
}
