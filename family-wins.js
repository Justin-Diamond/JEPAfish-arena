import featured from "./featured-game.json";
import { familyTest } from "./family-archive.js";
import flagship from "./best-games-long.json";
import small from "./small-wins.json";

const {elo,record} = flagship.find(g => g.test === featured.test);
export const familyWins = [...flagship.slice(0, 6), {...featured,elo,record}, ...small].sort((a,b)=>b.elo-a.elo);
export const winUrl = g =>
  `./?test=${familyTest(g.test) ?? g.test}&game=${g.game}&ply=${g.ply}&from=best`;
