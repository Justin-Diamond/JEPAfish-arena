// Only the hosted whitepaper and opponent pages use this entry point.
// They share the signup dialog without loading the Arena or its visit counter.
import React from "react";
import { createRoot } from "react-dom/client";
import CommunityLink from "./CommunitySignup";
import "./site-nav.js";
import { communityEndpoint } from "./community-api.js";

const slot = document.querySelector(".arena-header .community-slot");
if (slot && communityEndpoint) {
  const report = document.querySelector(".arena-header .dashboard-report");
  createRoot(slot).render(<CommunityLink base={new URL(".", report.href).href}/>);
}
