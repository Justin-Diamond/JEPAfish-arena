import { familyTest } from "./family-archive.js";
import flagship from "./best-games-long.json";
import small from "./small-wins.json";

export const familyWins = [...flagship.slice(0, 5), ...small].sort((a,b)=>b.elo-a.elo);
export const winUrl = g =>
  `./?test=${familyTest(g.test) ?? g.test}&game=${g.game}&ply=${g.ply}&from=best`;
