import { communityEndpoint as endpoint } from "./community-config.js";

// A fork or localhost copy must not submit to the production database.
export const communityEndpoint = location.origin === "https://jepafish.com" ? endpoint : "";
