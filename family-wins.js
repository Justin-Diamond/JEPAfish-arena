import flagship from "./best-games-long.json";
import small from "./small-wins.json";

export const familyWins = [...flagship.slice(0, 5), ...small].sort((a,b)=>b.elo-a.elo);
export const winUrl = g => g.engine
  ? `./?games=best&highlight=${g.test}&game=${g.game}`
  : `./?test=${g.test}&game=${g.game}&ply=${g.ply}`;
