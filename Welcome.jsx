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
      aria-haspopup="dialog">Meet JEPAfish</button>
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
        <h2 id="welcome-heading">Hi, I’m JEPA<i>fish</i>!</h2>
        <p>I’m setting out to test experimental methods in AI, and prove how powerful a tiny engine can be!
          With just <strong>198k parameters, and under 2MB</strong>, I’m currently rated <strong>{elo.toLocaleString("en-US")} Elo</strong> in my Arena.</p>
        <p>To collaborate, you can follow my creator on X or shoot him a text.
          We are always looking to push the boundaries of Chess!</p>
        <div className="welcome-links">
          <a href="https://x.com/justindiamondhq" target="_blank" rel="noopener noreferrer">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M1.5 1.75h6.3l5.46 7.29 6.35-7.29h2.38l-7.63 8.73 8.35 11.77h-6.22l-6.01-8.36-7.21 8.36H.9l8.5-9.82zm3.2 1.6 12.62 17.3h2.26L6.99 3.35z"/>
            </svg>Follow Justin on X
          </a>
          <a href="sms:+15165261021" aria-label="Text Justin at 516-526-1021"><Phone size={15} aria-hidden="true"/>516-526-1021</a>
        </div>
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
