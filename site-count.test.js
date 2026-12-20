import test from "node:test";
import assert from "node:assert/strict";
import {pageCount} from "./site-count.js";

const visit = {
  location:{hostname:"jepafish.com", href:"https://jepafish.com/?test=632&game=1&ply=24#feature"},
  navigator:{},
};

test("one canonical request excludes the current game, credentials and referrer", async () => {
  const calls=[];
  const fetch=async (url,options)=>{
    calls.push([url,options]);
    return {ok:true,json:async()=>({total_hits:42})};
  };
  assert.equal(await pageCount({...visit,fetch}),42);
  assert.deepEqual(calls, [[
    "https://hitscounter.dev/api/hit?url=https%3A%2F%2Fjepafish.com%2F&output=json",
    {credentials:"omit",referrerPolicy:"no-referrer",cache:"no-store"},
  ]]);
});

test("local builds, forks and privacy opt-outs never contact the counting service", async () => {
  let calls=0;
  for(const override of [
    {location:{hostname:"localhost"}}, {location:{hostname:"another.example"}},
    {navigator:{globalPrivacyControl:true}}, {navigator:{doNotTrack:"1"}}, {excluded:true},
  ]) await pageCount({...visit,...override,fetch:async()=>{calls++}});
  assert.equal(calls,0);
});

test("blocked or malformed results cannot break the game or show an invented total", async () => {
  for(const fetch of [
    async()=>{throw new Error("Network unavailable")},
    async()=>({ok:false}),
    async()=>({ok:true,json:async()=>({total_hits:"invalid"})}),
  ]) assert.equal(await pageCount({...visit,fetch}),undefined);
});
