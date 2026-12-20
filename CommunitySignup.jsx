import React, { useEffect, useRef, useState } from "react";
import { ArrowRight, CircleCheck, UsersRound } from "lucide-react";
import { communityEndpoint } from "./community-api.js";
import "./community-signup.css";

export function CommunityLink() {
  return communityEndpoint && <a className="home-community-link" href="#community">
    <UsersRound size={16} aria-hidden="true"/>Join the community
  </a>;
}

export default function CommunitySignup() {
  const section = useRef(null);
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState("");
  const busy = status === "sending";
  useEffect(() => {
    if (location.hash === "#community") section.current?.scrollIntoView();
  }, []);
  if (!communityEndpoint) return null;

  async function join(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const { name, email, phone, consent, website } = form.elements;
    const data = {
      name: name.value.trim(), email: email.value.trim(), phone: phone.value.trim(),
      consent: consent.checked, website: website.value.trim(),
    };
    if (!data.email && !data.phone) {
      setError("Enter an email address or a phone number to join.");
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
      setError("I couldn’t confirm your signup. Please check your connection and try again.");
    } finally {
      clearTimeout(timeout);
    }
    setStatus("idle");
  }

  return <section id="community" className="home-community" ref={section}
      tabIndex={-1} aria-labelledby="community-title">
    <div className="community-intro">
      <h2 id="community-title">Join the JEPA<em>fish</em> community</h2>
      <p>Follow my experiments with tiny chess engines, from new releases to the games that surprised me.</p>
      <p className="community-privacy">Your details stay private. <a href="mailto:justindiamondhq@gmail.com">Email Justin</a> to leave the list.</p>
    </div>
    {status === "joined" ? <p role="status" className="community-success">
      <CircleCheck size={26} aria-hidden="true"/> You’re on the list. Welcome to JEPAfish!
    </p> : <form method="post" onSubmit={join} onInput={() => setError("")}
        aria-label="Join the JEPAfish community" aria-busy={busy}>
      <p id="community-note">Add your email, phone number or both.</p>
      <div className="community-fields">
        <label><span>Name <small>(optional)</small></span>
          <input type="text" name="name" autoComplete="name" maxLength={80} readOnly={busy}/>
        </label>
        <label>Email
          <input type="email" name="email" autoComplete="email" spellCheck={false}
            maxLength={254} readOnly={busy} aria-describedby="community-note"/>
        </label>
        <label>Phone
          <input type="tel" name="phone" autoComplete="tel" maxLength={32}
            readOnly={busy} aria-describedby="community-note"/>
        </label>
      </div>
      <label hidden>Leave this field blank
        <input name="website" autoComplete="off" tabIndex={-1}/>
      </label>
      {error && <p className="community-error" role="alert">{error}</p>}
      <div className="community-submit">
        <label><input type="checkbox" name="consent" required disabled={busy}/>
          Justin can use the details I provide to contact me about JEPAfish.
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Joining…" : "Join the community"}<ArrowRight size={16} aria-hidden="true"/>
        </button>
      </div>
    </form>}
  </section>;
}
