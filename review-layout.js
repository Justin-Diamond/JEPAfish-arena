export const panelNames={
  board:"Board", history:"Evaluation history", moves:"Moves", recorded:"Recorded search",
  line0:"White’s line", line1:"Black’s line", choices:"Move scores", projection:"Projection",
  position:"Position evaluation", concepts:"Concepts", heatmap:"Piece heatmap", neurons:"Neurons",
};
export const columnNames=["Left","Middle","Right"];
const desktop=[
  ["history","moves","recorded"],
  ["board","line0","line1","choices","projection"],
  ["position","concepts","heatmap","neurons"],
];
const narrow=[["board","history","moves","position","concepts","line0","line1","choices","heatmap","neurons","recorded","projection"]];
export const defaultWidths=[29,38,33];
const canHide=id=>typeof id==="string" && id!=="board" && Object.hasOwn(panelNames,id);

// Keep primary actions in familiar places while the rest follow the stack.
const shortcuts=["board","moves","position","neurons"];
export function jumpTargets(order,available,hidden) {
  const visible=order.filter(id=>available.includes(id) && !hidden.includes(id));
  return {
    primary:shortcuts.filter(id=>visible.includes(id)),
    more:visible.filter(id=>!shortcuts.includes(id)),
  };
}

export function togglePanel(hidden,id) {
  if(!canHide(id))return hidden;
  return hidden.includes(id) ? hidden.filter(p=>p!==id) : [...hidden,id];
}

export function restoreLayout(saved,compact) {
  const defaults=compact?narrow:desktop;
  const list=saved?.columns;
  const valid=Array.isArray(list) && list.length===defaults.length && list.every(Array.isArray)
    && list.flat().every(p=>typeof p==="string" && Object.hasOwn(panelNames,p))
    && list.flat().length===Object.keys(panelNames).length && new Set(list.flat()).size===list.flat().length;
  const widths=saved?.widths;
  const sized=Array.isArray(widths) && widths.length===3 && widths.every(n=>Number.isFinite(n) && n>0)
    && Math.abs(widths[0]+widths[1]+widths[2]-100)<0.01;
  const hidden=Array.isArray(saved?.hidden) ? [...new Set(saved.hidden.filter(canHide))] : [];
  return {columns:valid ? list : defaults, widths:sized ? widths : defaultWidths, hidden};
}

// Keep slots for unavailable panels, so changing games or hiding an engine
// won't discard a user's arrangement.
export function movePanel(columns,id,target,before) {
  if (before===id || !columns[target] || !columns.flat().includes(id)) return columns;
  const next=columns.map(col=>col.filter(p=>p!==id));
  const at=next[target].indexOf(before);
  next[target].splice(at<0 ? next[target].length : at,0,id);
  return next;
}

// Widths are percentages of the space left after the two column handles.
export function fitWidths(widths,space) {
  const min=Math.min(100/3,100*309/space);
  const next=widths.map(n=>Math.max(min,n));
  let extra=next.reduce((a,b)=>a+b,0)-100;
  for (let i=0;i<3 && extra>0.00001;i++) {
    const largest=next.indexOf(Math.max(...next));
    const remove=Math.min(extra,next[largest]-min);
    next[largest]-=remove;
    extra-=remove;
  }
  return next;
}

export function resizeColumns(widths,divider,dx,space) {
  const next=fitWidths(widths,space);
  const min=Math.min(100/3,100*309/space);
  const change=Math.max(min-next[divider],Math.min(100*dx/space,next[divider+1]-min));
  next[divider]+=change;
  next[divider+1]-=change;
  return next;
}
