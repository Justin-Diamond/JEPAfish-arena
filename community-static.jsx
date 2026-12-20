// Only the hosted whitepaper and opponent pages use this entry point.
// They share the signup dialog without loading the Arena or its visit counter.
import React from "react";
import { createRoot } from "react-dom/client";
import CommunityLink from "./CommunitySignup";

const report = document.querySelector(".arena-header .dashboard-report");
if (report) {
  const slot = document.createElement("span");
  slot.className = "community-slot";
  report.before(slot);
  createRoot(slot).render(<CommunityLink base={new URL(".", report.href).href}/>);
}
