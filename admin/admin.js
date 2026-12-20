import {communityEndpoint} from "../community-config.js";

const el = id => document.getElementById(id);
const amount = n => n.toLocaleString("en-US");
const DAY = 86_400_000;
const IDLE = 15 * 60_000;
const PAGE_SIZE = 25;
const dateLabel = new Intl.DateTimeFormat("en-US", {month:"short",day:"numeric",timeZone:"UTC"});
const joinedLabel = new Intl.DateTimeFormat("en-US", {
  year:"numeric",month:"short",day:"numeric",hour:"2-digit",minute:"2-digit",
  timeZone:"UTC",hourCycle:"h23",
});
const stamp = value => new Date(value).toISOString().slice(0,10);
const joined = value => Number.isFinite(Date.parse(value)) ? joinedLabel.format(new Date(value)) : "—";
const count = n => Number.isSafeInteger(n) && n >= 0;
const fill = (id, value) => { el(id).textContent = value; };

// A public login shell never contains the password. The API authorizes every
// response. No secrets or responses go in cookies, storage or the URL.
let password = "";
let request;
let expiry = 0;
let idleTimer;
let members = [];
let page = 0;

function lock(message = "") {
  clearTimeout(idleTimer);
  request?.abort();
  request = null;
  expiry = 0;
  password = "";
  members = [];
  page = 0;
  el("dashboard").hidden = el("sign-out").hidden = true;
  el("gate").hidden = false;
  el("search").value = el("filter").value = el("password").value = "";
  el("sign-in").disabled = el("password").disabled = el("refresh").disabled = false;
  for (const id of ["updated","load-status","total-views","today","members","contacts",
    "new-members","month","bars","first-day","reading","last-day","rows","empty","result-count"]) {
    fill(id,"");
  }
  fill("login-status",message);
}

function expired() {
  if (expiry && Date.now() >= expiry) {
    lock("Signed out after 15 minutes of inactivity.");
    return true;
  }
  return false;
}

function activity() {
  if (!password || expired()) return;
  clearTimeout(idleTimer);
  expiry = Date.now() + IDLE;
  idleTimer = setTimeout(expired,IDLE + 50);
}

function drawTraffic(days, today) {
  const byDay = new Map(days.map(item => [item.date,item.views]));
  const series = Array.from({length:30},(_,i)=>{
    const date = today - DAY * (29-i);
    return {date,views:byDay.get(stamp(date)) ?? 0};
  });
  const max = Math.max(1,...series.map(row => row.views));
  fill("today",amount(series.at(-1).views));
  fill("month",amount(series.reduce((n,row)=>n + row.views,0))+" in 30 days");
  fill("first-day",dateLabel.format(series[0].date));
  fill("last-day",dateLabel.format(today));
  const bars = el("bars");
  bars.replaceChildren();
  let active;
  function read(button) {
    if (active) {
      active.setAttribute("aria-pressed","false");
      active.tabIndex = -1;
    }
    active = button;
    active.setAttribute("aria-pressed","true");
    active.tabIndex = 0;
    fill("reading",button.title);
  }
  series.forEach(({date,views},index)=>{
    const button = document.createElement("button");
    button.type = "button";
    button.title = dateLabel.format(date)+" · "+amount(views)+(views===1 ? " load" : " loads");
    button.setAttribute("aria-label",button.title);
    button.setAttribute("aria-pressed","false");
    button.tabIndex = -1;
    button.style.setProperty("--height",100 * views / max + "%");
    for (const event of ["focus","click","pointerenter"]) {
      button.addEventListener(event,()=>read(button));
    }
    button.addEventListener("keydown",e=>{
      const i = {ArrowLeft:index-1,ArrowRight:index+1,Home:0,End:29}[e.key];
      if (i !== undefined) {
        e.preventDefault();
        bars.children[i]?.focus();
      }
    });
    bars.append(button);
  });
  read(bars.lastElementChild);
}

function showContacts() {
  const query = el("search").value.trim().toLowerCase();
  const digits = /^[\d+().\s-]+$/.test(query) && query.replace(/\D/g,"");
  const method = el("filter").value;
  const matches = members.filter(m =>
    (!method || m[method]) && (
      [m.name,m.email,m.phone].some(value => value.toLowerCase().includes(query)) ||
      (digits && m.phone.replace(/\D/g,"").includes(digits))
    ));
  page = Math.min(page,Math.max(0,Math.ceil(matches.length / PAGE_SIZE)-1));
  const start = page * PAGE_SIZE;
  const end = Math.min(start + PAGE_SIZE,matches.length);
  const body = el("rows");
  body.replaceChildren();
  for (const member of matches.slice(start,end)) {
    const row = body.insertRow();
    for (const [label,value] of [["Name",member.name],["Email",member.email],
        ["Phone",member.phone],["Joined (UTC)",joined(member.joinedAt)]]) {
      const cell = row.insertCell();
      cell.dataset.label = label;
      cell.textContent = value || "—";
    }
  }
  el("empty").hidden = !!matches.length;
  fill("empty",members.length ? "No members match these filters." : "No one has joined yet.");
  fill("result-count",matches.length ? amount(start+1)+"–"+amount(end)+" of "+amount(matches.length) : "0 members");
  el("previous").disabled = !start;
  el("next").disabled = end >= matches.length;
}

function render(data) {
  if (!Array.isArray(data.members) || !Array.isArray(data.days) ||
      !data.days.every(d=>count(d.views)) || !count(data.totalViews)) throw new Error();
  const now = Date.now();
  const today = Math.floor(now / DAY) * DAY;
  members = data.members.map(m=>({
    name:String(m.name ?? ""), email:String(m.email ?? ""), phone:String(m.phone ?? ""),
    joinedAt:String(m.joinedAt ?? ""),
  })).sort((a,b)=>Date.parse(b.joinedAt) - Date.parse(a.joinedAt));
  fill("total-views",amount(data.totalViews));
  fill("members",amount(members.length));
  fill("contacts",amount(members.filter(m=>m.email).length)+" email · "+
    amount(members.filter(m=>m.phone).length)+" phone");
  fill("new-members",amount(members.filter(m=>Date.parse(m.joinedAt) >= today - 29 * DAY).length));
  fill("updated","Updated "+joined(new Date(now).toISOString())+" UTC");
  drawTraffic(data.days,today);
  showContacts();
}

async function load(secret) {
  if (request || !secret || expired()) return;
  const login = !password;
  const status = login ? "login-status" : "load-status";
  const controller = new AbortController();
  request = controller;
  const timeout = setTimeout(()=>controller.abort(),20_000);
  el("sign-in").disabled = el("password").disabled = el("refresh").disabled = true;
  fill(status,login ? "Signing in…" : "Refreshing…");
  try {
    const response = await fetch(communityEndpoint + "/admin", {
      method:"POST", credentials:"omit", cache:"no-store", referrerPolicy:"no-referrer",
      redirect:"error",signal:controller.signal,
      headers:{"Content-Type":"application/json",Authorization:"Bearer "+secret},
      body:"{}",
    });
    if (request !== controller) return;
    if (response.status === 401 || response.status === 403) {
      lock(login ? "Incorrect password. Try again." : "Access expired. Please sign in again.");
      el("password").focus();
      return;
    }
    if (response.status === 429) {
      fill(status,"Too many requests. Wait a moment before trying again.");
      return;
    }
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (request !== controller || expired()) return;
    render(data);
    password = secret;
    activity();
    fill(status,"");
    el("gate").hidden = true;
    el("dashboard").hidden = el("sign-out").hidden = false;
    if (login) el("overview").focus();
  } catch {
    if (request !== controller) return;
    if (login) lock("Couldn’t load the dashboard. Check the connection and try again.");
    else fill(status,"Refresh failed. Showing the last successful update.");
  } finally {
    clearTimeout(timeout);
    if (request === controller) {
      request = null;
      el("sign-in").disabled = el("password").disabled = el("refresh").disabled = false;
    }
  }
}

function start() {
  if (window.top !== window.self || !window.isSecureContext ||
      !/^(https:\/\/|http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$))/.test(communityEndpoint)) {
    fill("login-status","Secure sign-in is unavailable.");
    return;
  }
  lock();
  el("login").addEventListener("submit",event=>{
    event.preventDefault();
    const secret = el("password").value;
    el("password").value = "";
    load(secret);
  });
  el("refresh").addEventListener("click",()=>load(password));
  el("sign-out").addEventListener("click",()=>{
    lock("Signed out.");
    el("password").focus();
  });
  function filter() { page = 0; showContacts(); }
  el("search").addEventListener("input",filter);
  el("filter").addEventListener("change",filter);
  el("previous").addEventListener("click",()=>{ page--; showContacts(); });
  el("next").addEventListener("click",()=>{ page++; showContacts(); });
  for (const event of ["pointerdown","keydown","wheel","touchstart"]) {
    document.addEventListener(event,activity,{passive:true,capture:true});
  }
  window.addEventListener("pagehide",()=>lock());
  window.addEventListener("pageshow",()=>{ el("password").value = ""; });
  document.addEventListener("visibilitychange",expired);
}
start();
