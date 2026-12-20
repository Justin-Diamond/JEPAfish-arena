import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowRight, CircleCheck, UsersRound, X } from "lucide-react";
import { communityEndpoint } from "./community-api.js";
import "./community-signup.css";

export default function CommunityLink({base="./"}) {
  const dialog = useRef(null);
  if (!communityEndpoint) return null;
  return <>
    <button className="home-community-link" type="button"
        aria-haspopup="dialog" aria-controls="community-signup" onClick={()=>dialog.current.showModal()}>
      <UsersRound size={16} aria-hidden="true"/>Join the Community
    </button>
    {createPortal(<CommunitySignup dialog={dialog} base={base}/>, document.body)}
  </>;
}

function CommunitySignup({dialog, base}) {
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState("");
  const busy = status === "sending";
  useEffect(() => {
    // Keep existing links to the old inline form working.
    function openFromLink() {
      if (location.hash === "#community") dialog.current?.showModal();
    }
    openFromLink();
    window.addEventListener("hashchange",openFromLink);
    return ()=>window.removeEventListener("hashchange",openFromLink);
  }, [dialog]);

  async function join(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const { name, email, phone, consent, website } = form.elements;
    const data = {
      name: name.value.trim(), email: email.value.trim(), phone: phone.value.trim(),
      consent: consent.checked, website: website.value.trim(),
    };
    if (!/^[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+$/.test(data.email)) {
      setError("Enter a valid email address to join.");
      email.focus();
      return;
    }
    if (data.phone && (!/^\+?[\d().\s-]+$/.test(data.phone) ||
        !/^\d{7,15}$/.test(data.phone.replace(/\D/g, "")))) {
      setError("Check your phone number. Include 7 to 15 digits.");
      phone.focus();
      return;
    }

    setError("");
    setStatus("sending");
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch(communityEndpoint + "/join", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data), credentials: "omit", referrerPolicy: "no-referrer",
        redirect: "error", signal: controller.signal,
      });
      if (response.status === 200 || response.status === 201) {
        form.reset();
        setStatus("joined");
        return;
      }
      setError(response.status === 400 ? "Check your contact details and try again."
        : response.status === 429 ? "Too many attempts. Please try again in a few minutes."
        : "Signups are unavailable right now. Please try again later.");
    } catch {
      setError("The site couldn’t confirm your signup. Check your connection and try again.");
    } finally {
      clearTimeout(timeout);
    }
    setStatus("idle");
  }

  return <dialog id="community-signup" className="home-community" ref={dialog}
      aria-labelledby="community-title"
      onClose={()=>{
        if (location.hash==="#community") history.replaceState(history.state,"",location.pathname+location.search);
      }}
      onClick={event=>{if(event.target===event.currentTarget) dialog.current.close()}}>
    <div className="community-content">
      <button type="button" aria-label="Close signup" className="community-close"
          onClick={()=>dialog.current.close()}><X size={19} aria-hidden="true"/></button>
      <div className="community-intro">
        <img src={base+"jepafish-320.webp"} width="68" height="68" alt=""/>
        <h2 id="community-title">Join the JEPA<em>fish</em> community</h2>
        {status !== "joined" && <p>Get updates from Justin on new JEPAfish releases, experiments and standout games.</p>}
      </div>
      {status === "joined" ? <p role="status" className="community-success">
        <CircleCheck size={26} aria-hidden="true"/> You’re on the list. Welcome to JEPAfish!
      </p> : <form method="post" onSubmit={join} onInput={() => setError("")}
          aria-label="Join the JEPAfish community" aria-busy={busy}>
        <div className="community-fields">
          <label><span>Email <small>(required)</small></span>
            <input type="email" name="email" autoComplete="email" spellCheck={false}
              maxLength={254} readOnly={busy} required/>
          </label>
          <label><span>Name <small>(optional)</small></span>
            <input type="text" name="name" autoComplete="name" maxLength={80} readOnly={busy}/>
          </label>
          <label><span>Phone <small>(optional)</small></span>
            <input type="tel" name="phone" autoComplete="tel" maxLength={32}
              readOnly={busy}/>
          </label>
        </div>
        <label hidden>Leave this field blank
          <input name="website" autoComplete="off" tabIndex={-1}/>
        </label>
        {error && <p className="community-error" role="alert">{error}</p>}
        <div className="community-submit">
          <label><input type="checkbox" name="consent" required disabled={busy}/>
            Allow Justin to send JEPAfish updates using these contact details.
          </label>
          <button type="submit" disabled={busy}>
            {busy ? "Joining…" : "Join the community"}<ArrowRight size={16} aria-hidden="true"/>
          </button>
        </div>
      </form>}
      <p className="community-privacy">Your details stay private. <a href="mailto:justindiamondhq@gmail.com">Email Justin</a> to leave the list.</p>
    </div>
  </dialog>;
}
