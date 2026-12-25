// The two 60+0.6 studies use the Event numbers in their original PGNs.
const starts = {minnow:90000, guppy:96000};

export function familyTest(key) {
  const match = /^(minnow|guppy)-(\d+)$/.exec(key);
  return match && +match[2] < 35 ? starts[match[1]] + Number(match[2]) : null;
}

export function familySource(test) {
  if (!Number.isInteger(+test)) return null;
  return Object.keys(starts).find(name => test >= starts[name] && test < starts[name]+35);
}

export function familyMatch(text, testId) {
  const games = text.trim().split(/\n+(?=\[Event )/)
    .filter(pgn => pgn.startsWith('[Event "OpenBench ' + testId + '"]'))
    .map((pgn, index) => {
      const tag = key => pgn.match(new RegExp('^\\['+key+' "([^"]+)"\\]', 'm'))?.[1];
      const names = ["White","Black"].map(key => tag(key)
        ?.replace("NNUEminnow","NNUE Minnow Benchmark").replace("NNUEguppy","NNUE Guppy Benchmark"));
      if (!names.every(Boolean)) throw Error("Missing replay player");
      return {testId, gameNumber:index+1, id:testId+"-"+(index+1), matchGames:100,
        names, opening:tag("Opening"), result:tag("Result"), pgn, frames:[]};
    });
  if (games.length !== 100) throw Error("Incomplete match archive");
  return games;
}
