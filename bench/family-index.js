// Build a compact Games listing. Full move records stay in the two original PGN archives.
import {readFileSync, writeFileSync} from "node:fs";
import {gunzipSync, gzipSync} from "node:zlib";
import assert from "node:assert/strict";
import {familyMatch, familyTest} from "../family-archive.js";

const index = ["minnow","guppy"].flatMap(family => {
  const root = new URL("../public/"+family+"/", import.meta.url);
  const text = gunzipSync(readFileSync(new URL("games.pgn.gz",root))).toString();
  const {matches,clock} = JSON.parse(readFileSync(new URL("results.json",root)));
  assert.equal(matches.length,35);
  return matches.map((match,i) => {
    const id = familyTest(family+"-"+i);
    const games = familyMatch(text,id).map(({pgn, frames, matchGames, ...row})=>row);
    const label = name => name.replace("NNUEminnow","NNUE Minnow Benchmark").replace("NNUEguppy","NNUE Guppy Benchmark");
    const dev=label(match.player), base=label(match.opponent);
    let wins=0, draws=0, losses=0;
    for (const g of games) {
      assert(g.names.includes(dev) && g.names.includes(base),g.id);
      if (g.result==="1/2-1/2") draws++;
      else if (g.names[g.result==="1-0" ? 0 : 1]===dev) wins++;
      else losses++;
    }
    assert.deepEqual([wins,draws,losses],[match.w,match.d,match.l]);
    return {test:{id,dev,base,games:games.length,wins,draws,losses,finished:true,tc:clock,scope:"family"},games};
  });
});
writeFileSync(new URL("../public/arena384/family-games.bin",import.meta.url),gzipSync(JSON.stringify(index),{level:9}));
