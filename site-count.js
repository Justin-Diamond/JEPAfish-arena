// One public total per loaded app page. Never send location.href, FENs, links,
// search terms, a visitor identifier, or the referring page to the counter.
const site = "https://jepafish.com/";
const key = encodeURIComponent(site);
const service = "https://hitscounter.dev";
const preference = "jepafish.excludeFromCount";

export async function pageCount({location,navigator,fetch,excluded}) {
  if (location.hostname !== "jepafish.com" || excluded ||
      navigator.globalPrivacyControl || navigator.doNotTrack === "1") return;
  try {
    const response = await fetch(service + "/api/hit?url=" + key + "&output=json", {
      credentials:"omit", referrerPolicy:"no-referrer", cache:"no-store",
    });
    if (!response.ok) return;
    const {total_hits} = await response.json();
    if (Number.isSafeInteger(total_hits) && total_hits >= 0) return total_hits;
  } catch { /* Blocking or an unavailable counter must not interrupt a game. */ }
}

function mount(footer) {
  let excluded = false;
  try { excluded = localStorage.getItem(preference)==="1"; } catch { /* Storage unavailable. */ }
  const details = document.createElement("details");
  details.className = "site-count";
  const summary = document.createElement("summary");
  summary.textContent = "Page loads";
  const history = document.createElement("a");
  history.href = service + "/history?url=" + key;
  history.textContent = "View daily totals";
  history.target = "_blank";
  history.rel = "noopener noreferrer";
  details.append(summary, history, "Hits Counter receives your IP address and a single site address. Moves stay in your browser.");
  if (navigator.globalPrivacyControl || navigator.doNotTrack === "1") {
    details.append(" Your browser has opted out.");
  } else {
    const toggle = document.createElement("button");
    toggle.type = "button";
    const update = () => { toggle.textContent = excluded ? "Count my future visits" : "Exclude my future visits"; };
    toggle.addEventListener("click", () => {
      try {
        localStorage.setItem(preference, excluded ? "0" : "1");
        excluded = !excluded;
        update();
      } catch { toggle.textContent = "Your browser could not save this preference."; }
    });
    update();
    details.append(toggle);
  }
  footer.append(details);
  const load = async () => {
    const total = await pageCount({location,navigator,fetch,excluded});
    if (total != null) summary.textContent = "Page loads · " + total.toLocaleString("en-US");
  };
  if (document.prerendering) document.addEventListener("prerenderingchange",load,{once:true});
  else load();
}

if (typeof document !== "undefined" && location.hostname === "jepafish.com") {
  const footer = document.querySelector(".author-footer .author-license");
  if (footer) mount(footer);
}
