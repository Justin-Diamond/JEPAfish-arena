import { communityEndpoint as endpoint } from "./community-config.js";

// A fork or localhost copy must not submit to the production database.
export const communityEndpoint = location.origin === "https://jepafish.com" ? endpoint : "";

function recordVisit() {
  // Only a daily total. Never include the route, game, referrer or a visitor ID.
  if (!communityEndpoint || navigator.globalPrivacyControl || navigator.doNotTrack === "1") return;
  fetch(communityEndpoint + "/view", {
    method: "POST", headers: {"Content-Type":"application/json"}, body:"{}",
    cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer",
    redirect: "error", keepalive:true,
  }).catch(()=>{});
}

if (document.prerendering) document.addEventListener("prerenderingchange",recordVisit,{once:true});
else recordVisit();
