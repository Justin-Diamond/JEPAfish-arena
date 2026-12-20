/**
 * Build the public Arena workbook after refreshing field.json, study-data
 * and export_openbench_pgn.py. Run from the repository root with Node and
 * @oai/artifact-tool, setting PYTHON and SPREADSHEETS_SKILL to the bundled
 * Python executable and spreadsheets skill folder. Add --preview for a
 * scratch build with PNG previews instead of publishing the workbook.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { FileBlob, SpreadsheetFile, Workbook } from '@oai/artifact-tool';

const root = path.resolve(process.env.PROJECT_ROOT || '.');
const web = path.join(root, 'public');
const work = path.join(root, 'tmp', 'championship');
const preview = process.argv.includes('--preview');
const file = path.join(work, 'Championship.xlsx');
const site = 'https://justin-diamond.github.io/JEPAfish/';
const project = 'https://github.com/Justin-Diamond/JEPAfish';
const attribution = 'https://creativecommons.org/licenses/by/4.0/';
const py = process.env.PYTHON || 'python';
const tools = path.join(process.env.SPREADSHEETS_SKILL, 'container_tools');
const run = (args, input) => execFileSync(py, ['-B', ...args], {
  cwd: web, encoding: 'utf8', input, windowsHide: true,
});
await fs.mkdir(work, {recursive:true});

// Each OpenBench test ID has one PGN with 50 color-reversed opening pairs.
const data = JSON.parse(await fs.readFile(path.join(web, 'arena384', 'field.json'), 'utf8'));
const {rows, matches, counts} = data;
const {players, dates, ids} = JSON.parse(run(['-c', String.raw`
import csv, json, re, zipfile
with open('study-data/field.csv', encoding='utf-8-sig', newline='') as f:
    players = {r['engine_id']: r for r in csv.DictReader(f)}
with zipfile.ZipFile('JEPAfish-OpenBench-PGN.zip') as z:
    dates, ids = [], []
    for file in z.namelist():
        if not file.endswith('.pgn'):
            continue
        ids.append(int(file.split('/')[1].split(' ')[0]))
        found = re.findall(rb'^\[Date "(\d{4}\.\d{2}\.\d{2})"\]', z.read(file), re.M)
        assert len(found) == 100
        dates.extend(found)
print(json.dumps(dict(players=players, ids=ids, dates=[d.decode().replace('.','-') for d in (min(dates),max(dates))])))
`]));
const display = key => players[key].engine;
const pair = m => [m.dev,m.base].sort().join('|');
matches.sort((a,b) => a.id-b.id);
assert(data.final && data.poolComplete && data.acplComplete);
assert.equal(rows.length, Object.keys(players).length);
assert.equal(new Set(rows.map(row => display(row.name))).size, rows.length);
assert.equal(matches.length, rows.length*(rows.length-1)/2);
assert.equal(new Set(matches.map(pair)).size, matches.length);
assert.equal(matches.length*100, counts.games);
assert.deepEqual(matches.map(m => m.id), ids.sort((a,b) => a-b));
assert(matches.every(m => m.dev !== m.base && m.verified && m.acplComplete && m.games === 100));
rows.forEach((r, i) => {
  const p = players[r.name];
  assert.equal(r.rank, i+1);
  assert.equal(+p.elo, r.elo);
  assert.equal(+p.games, r.games);
});
const main = rows.find(r => display(r.name) === 'JEPAfish');
const rivals = rows.filter(r => r !== main).map(r => {
  const i = matches.findIndex(m => pair(m) === pair({dev:main.name, base:r.name}));
  assert(i >= 0);
  return {r, m:matches[i], line:i+7, first:matches[i].dev===main.name};
});

const wb = Workbook.create();
const sheets = ['Standings','JEPAfish','Metrics','Matches','Methods'].map(n => wb.worksheets.add(n));
const [stand, head, stats, all, methods] = sheets;
const int = '#,##0', ratio = '0.0%', two = '#,##0.00', ms = '0.000', pct = '0.00%';
const family = 'Helvetica Neue', ink = '#25221E', umber = '#7C4C19', sand = '#FAE7C5';
const border = {style:'thin',color:'#CEAD79'};
const end = rows.length + 6, last = matches.length + 6, opponentEnd = end - 1;
const column = i => String.fromCharCode(65+i);
const region = (s, ref) => s.getRange(ref);
const text = (s, ref, val) => { region(s,ref).values = [[val]]; };
const form = (s, ref, vals) => { region(s,ref).formulas = vals; };
const views = [];
function layout(s, title, widths, bottom, frozen, note, headers) {
  const right = column(widths.length);
  views.push({name:s.name, right, bottom, frozen, cols:headers?.length, links:{}});
  s.showGridLines = false;
  s.tabColor = s===stand || s===head ? '#4B3521' : '#C6A06A';
  const body = region(s,`A2:${right}${bottom}`).format;
  body.verticalAlignment = 'center';
  body.font = {name:family,size:10,color:ink};
  body.rowHeight = 14;
  [2.83203125,...widths].forEach((w,i) => { region(s,column(i)+'1').format.columnWidth = w; });
  text(s,'B2',title);
  const heading = region(s,'B2:'+right+'2').format;
  heading.horizontalAlignment = 'left';
  heading.font = {name:family,bold:true,size:14,color:ink};
  heading.rowHeight = 23;
  heading.borders = {bottom:border};
  text(s,'B3',s.name);
  region(s,'B3').format.font = {name:family,size:10,color:umber,bold:true};
  region(s,'A4').format.rowHeight = 6;
  if (!headers) return;
  text(s,'B5',note);
  region(s,'B5').format.font = {name:family,size:10,italic:true,color:'#564D42'};
  const row = region(s,'B6:'+column(headers.length)+'6');
  row.values = [headers];
  row.format.fill = '#F2F2F2';
  row.format.font = {name:family,size:10,bold:true,color:ink};
  row.format.horizontalAlignment = 'center';
  const bodyRows = region(s,'B7:'+column(headers.length)+bottom);
  bodyRows.format.horizontalAlignment = 'right';
  for (let i=8; i<=bottom; i+=2) region(s,'B'+i+':'+column(headers.length)+i).format.fill = '#FAF9F6';
  s.freezePanes.freezeRows(6);
  s.freezePanes.freezeColumns(frozen);
}
function numbers(s, until, formats) {
  Object.entries(formats).forEach(([col,format]) => {
    const cells = region(s, col+'7:'+col+until);
    if (format==='left') cells.format.horizontalAlignment = 'left';
    else cells.setNumberFormat(format);
  });
}
function mark(s, ref) {
  const range = region(s,ref);
  range.format.fill = sand;
  range.format.font = {name:family,size:10,bold:true,color:ink};
}
function link(s,ref,url) {
  assert(url.startsWith(site) || url===project || url===attribution);
  views[sheets.indexOf(s)].links[ref] = url;
  region(s,ref).format.font = {name:family,size:10,underline:'single',color:'#085B78'};
}
function score(win,draw,games) { return `=IFERROR((${win}+${draw}/2)/${games},"n.a.")`; }

layout(stand,'JEPAfish Arena championship',[8,33,10,12,12,10,9,9,9,11,10,11],end,3,
  `${rows.length} engines played ${counts.games.toLocaleString('en-US')} games. The 95% intervals apply to this Arena’s Elo scale. See Methods for the time control and calibration.`,
  ['Rank','Engine','Elo','95% low','95% high','Games','Wins','Draws','Losses','Score','ACPL','ms/move']);
layout(head,'JEPAfish against each opponent',[8,33,8,8,8,9,10,10,3,...Array(9).fill(9)],opponentEnd+1,3,
  'Ranks refer to the full field. Wins, losses and scores are from JEPAfish’s perspective. Select a match number to replay the games.',
  ['Rank','Opponent','Wins','Draws','Losses','Games','Score','Match']);
layout(stats,'Engine size, search and move quality',[33,15,18,13,12,9,13,11,11,10,11,11,10,11],end,2,
  'Sizes use decimal MB. Depth is in plies. The 95% intervals cover average centipawn loss (ACPL). Blank cells indicate missing measurements.',
  ['Engine','Parameters','Training games','Weights MB','Total MB','Depth','Nodes/move','Nodes/s','ms/move','ACPL','95% low','95% high','Best %','Samples']);
layout(all,'OpenBench match records',[10,33,33,9,9,9,9,10,10,10,9,9],last,4,
  'Each match uses 50 openings with colors reversed. The score is for engine A. Select the match number to view all 100 games.',
  ['Match','Engine A','Engine B','A wins','Draws','B wins','Games','A score','A ACPL','B ACPL','A ms','B ms']);

region(all,'B7:G'+last).values = matches.map(m=>[String(m.id),display(m.dev),display(m.base),m.w,m.d,m.l]);
form(all,'H7:I'+last,matches.map((m,i)=> {
  const t = i+7;
  return [`=SUM(E${t}:G${t})`,score('E'+t,'F'+t,'H'+t)];
}));
region(all,'J7:M'+last).values = matches.map(m=>[m.devStats.acpl,m.baseStats.acpl,m.devStats.ms,m.baseStats.ms]);
numbers(all,last,{C:'left',D:'left',E:int,F:int,G:int,H:int,I:ratio,J:two,K:two,L:ms,M:ms});
region(all,'B7:B'+last).format.horizontalAlignment='center';
matches.forEach((m,i) => {
  if ([m.dev,m.base].includes(main.name)) mark(all,`C${i+7}:M${i+7}`);
  link(all,'B'+(i+7),site+'?games='+m.id);
});

region(stats,'B7:O'+end).values = rows.map(r => {
  const games = players[r.name].training_games;
  const training = /^\d+$/.test(games) ? +games : games.replace(/^(\d+) /,(_,v) => Number(v).toLocaleString('en-US')+' ');
  return [display(r.name),r.parameters,training,r.weightMB,r.mb,r.depth,r.nodes,r.nps,r.ms,r.acpl,...r.acplCI,r.bestPct/100,r.n];
});
numbers(stats,end,{B:'left',C:int,D:int,E:'0.000',F:'0.000',G:two,H:int,I:int,J:ms,K:two,L:two,M:two,N:pct,O:int});
mark(stats,'B'+(main.rank+6)+':O'+(main.rank+6));
region(stand,'B7:B'+end).values = rows.map(r=>[r.rank]);
region(stand,'D7:F'+end).values = rows.map(r=>[r.elo,r.eloLo,r.eloHi]);
form(stand,'C7:C'+end,rows.map((r,i)=>['=Metrics!B'+(i+7)]));
form(stand,'G7:M'+end,rows.map((r,i) => {
  const t = i+7;
  const sum = (field,player)=>`SUMIFS(Matches!$${field}$7:$${field}$${last},Matches!$${player}$7:$${player}$${last},$C${t})`;
  const total = (a,b)=>'='+sum(a,'C')+'+'+sum(b,'D');
  return [`=SUM(H${t}:J${t})`,total('E','G'),total('F','F'),total('G','E'),score('H'+t,'I'+t,'G'+t),'=Metrics!K'+t,'=Metrics!J'+t];
}));
numbers(stand,end,{B:int,C:'left',D:int,E:int,F:int,G:int,H:int,I:int,J:int,K:pct,L:two,M:ms});
region(stand,'B7:B'+end).format.horizontalAlignment='center';
region(stand,'D7:D'+end).format.font = {name:family,size:10,bold:true,color:umber};
mark(stand,'B'+(main.rank+6)+':M'+(main.rank+6));

form(head,'B7:G'+opponentEnd,rivals.map(({r,line,first})=>[
  '=Standings!B'+(r.rank+6),'=Standings!C'+(r.rank+6),
  ...[first?'E':'G','F',first?'G':'E','H'].map(col=>'=Matches!'+col+line)
]));
form(head,'H7:I'+opponentEnd,rivals.map(({m,line,first},i)=>[
  first?'=Matches!I'+line:score('D'+(i+7),'E'+(i+7),'G'+(i+7)),
  '=Matches!B'+line
]));
text(head,'C'+end,'All opponents');
form(head,'D'+end+':H'+end,[['H','I','J','G','K'].map(col=>'=Standings!'+col+(main.rank+6))]);
region(head,'B'+end+':I'+end).format.borders = {top:border};
region(head,'C'+end+':H'+end).format.font = {name:family,size:10,bold:true,color:ink};
numbers(head,end,{B:int,C:'left',D:int,E:int,F:int,G:int,H:ratio});
region(head,'B7:B'+opponentEnd).format.horizontalAlignment='center';
rivals.forEach(({r,m},i)=>{
  if(display(r.name)==='NNUE Benchmark') mark(head,`B${i+7}:I${i+7}`);
  link(head,'I'+(i+7),site+'?games='+m.id);
});

const notes = [
  ['First game',new Date(dates[0]+'T00:00:00Z')],['Last game',new Date(dates[1]+'T00:00:00Z')],
  ['Schedule','Each active engine faced every other engine in 100 games. The dates come from OpenBench PGN headers.'],
  ['Time control','OpenBench requested 20 ms per move. Actual times include communication and vary with machine load.'],
  ['Score','Each win earns one point and each draw earns half a point. Score is the share of available points earned.'],
  ['Local Elo','A Bradley–Terry fit with a small draw prior ranks this field. Human ratings and other engine lists use different scales.'],
  ['Calibration','Tiny JEPAfish played 400 separate games against Elo-limited Stockfish 19. Those games set the scale and stay outside the standings.'],
  ['Stockfish 19',rows.some(r => /Stockfish 19.*2,?400/i.test(r.name))
    ? 'Two entries share an engine. One has no Elo cap. The other uses UCI_Elo 2400, a setting distinct from its measured Arena Elo.'
    : 'The round robin used Stockfish 19 without an Elo cap. The time limit still applied.'],
  ['Rating intervals','The 95% intervals use 5,000 bootstrap samples of paired openings. They do not adjust for multiple comparisons.'],
  ['Move selection','The judge sampled up to one early and one late move per side in each game. Best % measures agreement with its first choice.'],
  ['Centipawn loss','Stockfish 19 judged each position at 12,000 nodes, one thread and 16 MiB hash. Loss was capped at 1,000 centipawns.'],
  ['ACPL intervals','Lower average centipawn loss is better. The 95% intervals use 2,000 bootstrap samples grouped by opening.'],
  ['Search','Mean depth and nodes use reported moves outside the opening book. Engines count work differently, especially neural policies.'],
  ['Zero depth','Tiny Searchless JEPAfish and Oracle JEPAfish evaluate legal successors without searching replies. Candidate scoring still costs time.'],
  ['Parameters and size','Total MB includes the engine and its neural weights. Shared runtimes and working memory are excluded.'],
  ['Training games','Unknown means the count was unavailable. A pool or cap describes available games. N/A marks engines without neural training.'],
  ['Field data','Arena ratings, match records and methodology (JSON)','arena384/field.json'],
  ['Engine data','Public engine names, training data and measurements (CSV)','study-data/field.csv'],
  ['Game records','Download the OpenBench PGNs and match index (ZIP)','JEPAfish-OpenBench-PGN.zip'],
  ['Replay','Open the public OpenBench match browser','?openbench=1'],
  ['Original analysis','JEPAfish Arena by Justin Diamond on GitHub',project],
  ['Reuse','CC BY 4.0 allows commercial reuse. Credit Justin Diamond, link the license and note any changes.',attribution],
  ['Scope','The license covers the original analysis only. Facts and third-party work are outside its scope.'],
];
layout(methods,'Schedule, measurement and sources',[25,119],notes.length+4,0);
region(methods,'B5:C'+(notes.length+4)).values = notes.map(([k,v])=>[k,v]);
region(methods,'C5:C6').setNumberFormat('mmm d, yyyy');
region(methods,'C5:C6').format.horizontalAlignment='left';
region(methods,'B5:B'+(notes.length+4)).format.font = {name:family,size:10,bold:true,color:umber};
notes.forEach(([,v,url],i)=>{
  const line = i+5;
  if (i%2) region(methods,`B${line}:C${line}`).format.fill = '#FAF9F6';
  if (v.length>104) region(methods,'C'+line).format.wrapText=true;
  if(url) link(methods,'C'+line,new URL(url,site).href);
});

// Use opponent rank as a compact category so each score has a readable label.
const chart = head.charts.add('bar',[region(head,'B6:B'+opponentEnd),region(head,'H6:H'+opponentEnd)]);
chart.setPosition('K7','S'+opponentEnd);
chart.title='JEPAfish score by opponent rank';
chart.titleTextStyle.typeface=family;
chart.titleTextStyle.fontSize=13;
chart.hasLegend=false;
chart.series.items[0].fill='#A97537';
chart.xAxis={axisType:'textAxis',textStyle:{typeface:family,fontSize:11}};
chart.yAxis={numberFormatCode:'0%',numberFormatSourceLinked:false,textStyle:{typeface:family,fontSize:12}};
wb.recalculate();
assert.equal(chart.series.items.length,1);
console.log(chart.series.items[0].categoryFormula,chart.series.items[0].formula);
function verify(book){
  const grid = n => book.worksheets.getItem(n);
  const totals = region(grid('Standings'),'G7:K'+end).values;
  totals.forEach(([games,w,d,l,p],i)=>{
    const r=rows[i];
    assert.deepEqual([games,w,d,l],[r.games,r.w,r.d,r.l]);
    assert(Math.abs(100*p-r.scorePct)<0.00501);
  });
  const series = region(grid('JEPAfish'),'B7:I'+opponentEnd).values;
  series.forEach(([rank,name,w,d,l,games,p,id],i)=>{
    const {r,m,first}=rivals[i];
    assert.deepEqual([rank,name,w,d,l,games,String(id)],[r.rank,display(r.name),first?m.w:m.l,m.d,first?m.l:m.w,100,String(m.id)]);
    assert(Math.abs(100*p-(first?m.scorePct:100-m.scorePct))<1e-8);
  });
  const records=region(grid('Matches'),'B7:I'+last).values;
  records.forEach(([id,a,b,w,d,l,g,p],i)=>{
    const m=matches[i];
    assert.deepEqual([String(id),a,b,w,d,l,g],[String(m.id),display(m.dev),display(m.base),m.w,m.d,m.l,m.games]);
    assert(Math.abs(p*100-m.scorePct)<1e-8);
  });
  assert.equal(records.reduce((acc,v)=>acc+v[6],0),counts.games);
}
verify(wb);
console.log((await wb.inspect({kind:'region',sheetId:'Standings',range:`B${main.rank+6}:M${main.rank+6}`,maxChars:500})).ndjson);
console.log((await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:5}})).ndjson);
if(preview) for(const {name,right,bottom} of views){
  const png=await wb.render({sheetName:name,range:`A1:${right}${Math.min(bottom,37)}`,scale:1,format:'png'});
  await fs.writeFile(path.join(work,name+'.png'),new Uint8Array(await png.arrayBuffer()));
}
await (await SpreadsheetFile.exportXlsx(wb)).save(file);

// Native URL relationships and two-dimensional freeze panes are not exposed
// together by the exporter. Keep the worksheet elements in ECMA-376 order.
run(['-c', String.raw`
import json, sys, xml.etree.ElementTree as E, zipfile
file, views, points = json.load(sys.stdin)
main = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
pkg = 'http://schemas.openxmlformats.org/package/2006/relationships'
def q(tag): return '{%s}%s' % (main,tag)
def xml(e): return E.tostring(e,encoding='UTF-8',xml_declaration=True)
with zipfile.ZipFile(file) as z:
    contents = {n:z.read(n) for n in z.namelist()}
E.register_namespace('x',main)
E.register_namespace('r',rel)
E.register_namespace('',pkg)
for idx,v in enumerate(views,1):
    filename = 'xl/worksheets/sheet%d.xml'%idx
    relfile = 'xl/worksheets/_rels/sheet%d.xml.rels'%idx
    ws = E.fromstring(contents[filename])
    if v['frozen']:
        view = ws.find(q('sheetViews')+'/'+q('sheetView'))
        for elt in list(view):
            if elt.tag in (q('pane'),q('selection')): view.remove(elt)
        view.insert(0,E.Element(q('pane'),xSplit=str(v['frozen']),ySplit='6',
                     topLeftCell=chr(65+v['frozen'])+'7',activePane='bottomRight',state='frozen'))
        E.SubElement(view,q('selection'),pane='bottomRight')
    if v['links']:
        rels = E.fromstring(contents[relfile]) if relfile in contents else E.Element('{%s}Relationships'%pkg)
        links = E.Element(q('hyperlinks'))
        before = {'printOptions','pageMargins','pageSetup','headerFooter','drawing','extLst'}
        ws.insert(next((i for i,c in enumerate(ws) if c.tag.split('}')[-1] in before),len(ws)),links)
        for j,(ref,url) in enumerate(v['links'].items(),1):
            rid='web%d'%j
            E.SubElement(links,q('hyperlink'),{'ref':ref,'{%s}id'%rel:rid})
            E.SubElement(rels,'{%s}Relationship'%pkg,Id=rid,Type=rel+'/hyperlink',Target=url,TargetMode='External')
        contents[relfile]=xml(rels)
    contents[filename]=xml(ws)
# Excel and non-calculating viewers need the same plotted values. The exporter
# currently leaves caches empty for chart series driven by formula cells.
name = next(n for n in contents if n.endswith('/chart1.xml'))
chart = E.fromstring(contents[name])
c = '{http://schemas.openxmlformats.org/drawingml/2006/chart}'
a = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
E.register_namespace('c',c[1:-1])
E.register_namespace('a',a[1:-1])
for i,tag in enumerate(['strCache','numCache']):
    cache = chart.find('.//'+c+tag)
    for pt in cache.findall(c+'pt'): cache.remove(pt)
    cache.find(c+'ptCount').set('val',str(len(points)))
    for idx,point in enumerate(points):
        E.SubElement(E.SubElement(cache,c+'pt',idx=str(idx)),c+'v').text=str(point[i])
x = chart.find('.//'+c+'catAx')
for tag in ['majorGridlines','minorGridlines']:
    for line in x.findall(c+tag): x.remove(line)
y = chart.find('.//'+c+'valAx')
for tag,val in [('max','1'),('min','0')]:
    E.SubElement(y.find(c+'scaling'),c+tag,val=val)
E.SubElement(y,c+'majorUnit',val='0.25')
for line in y.findall(c+'majorGridlines'):
    line.find('.//'+a+'srgbClr').set('val','F2F2F2')
    line.find('.//'+a+'prstDash').set('val','solid')
contents[name]=xml(chart)
with zipfile.ZipFile(file,'w',zipfile.ZIP_DEFLATED) as z:
    for name,value in contents.items(): z.writestr(name,value)
`],JSON.stringify([file,views,region(head,'B7:H'+opponentEnd).values.map(row=>[row[0],row[6]])]));
// On Windows the bundled formatter calls a POSIX-only file-mode function.
// Keep the temporary file's inherited ACL instead of copying Unix mode bits.
const windows = process.platform==='win32' ? ['-c',
  'import os,runpy,sys; os.fchmod=getattr(os,"fchmod",lambda fd,mode: None); sys.argv.pop(0); sys.path.insert(0,os.path.dirname(sys.argv[0])); runpy.run_path(sys.argv[0],run_name="__main__")'] : [];
const runTool = (name,args=[]) => console.log(run([...windows,path.join(tools,name+'.py'),file,...args]).trim());
const printOpts = ['--middle',...views.flatMap(v=>['--print-output',v.name])];
runTool('set_default_font',printOpts);
runTool('check_style',[...printOpts,...views.flatMap(v=>[
  '--title',v.name+'!B2:'+v.right+'2','--gutter',v.name+'!A',
  ...(v.cols?['--neutral-header',v.name+'!B6:'+column(v.cols)+'6']:[]),
]),'--result-body','Metrics!D7:D'+end]);
runTool('check_formulas',['--direct-link','Standings!C7:C'+end,'--direct-link','Standings!L7:M'+end,
  '--direct-link','JEPAfish!B7:G'+opponentEnd,'--direct-link','JEPAfish!I7:I'+opponentEnd,
  '--direct-link',`JEPAfish!D${end}:H${end}`,'--subtotal','Matches!H7:H'+last,'--subtotal','Standings!G7:G'+end]);
runTool('check_worksheet_order');
run(['-c',String.raw`
import json, sys, xml.etree.ElementTree as E, zipfile
file, views = json.load(sys.stdin)
with zipfile.ZipFile(file) as z:
    for idx,v in enumerate(views,1):
        ws = E.fromstring(z.read('xl/worksheets/sheet%d.xml'%idx))
        if v['frozen']:
            pane = ws.find('.//{*}pane')
            assert pane.get('xSplit') == str(v['frozen']) and pane.get('ySplit')=='6'
        if not v['links']: continue
        rels = E.fromstring(z.read('xl/worksheets/_rels/sheet%d.xml.rels'%idx))
        targets = {e.get('Id'):e.get('Target') for e in rels if e.get('TargetMode')=='External'}
        links = {e.get('ref'):targets[e.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')] for e in ws.findall('.//{*}hyperlink')}
        assert links == v['links']
    chart = E.fromstring(z.read(next(n for n in z.namelist() if n.endswith('/chart1.xml'))))
    assert chart.find('.//{*}catAx/{*}majorGridlines') is None
    assert chart.find('.//{*}ser/{*}spPr/{*}solidFill/{*}srgbClr').get('val')=='A97537'
    assert len(chart.findall('.//{*}numCache/{*}pt'))==len(views[1]['links'])
`],JSON.stringify([file,views]));
const saved = await SpreadsheetFile.importXlsx(await FileBlob.load(file));
saved.recalculate();
verify(saved);
// Exercise a valid zero and an undefined score in memory only, then restore.
const first = rivals[0], source = saved.worksheets.getItem('Matches');
const scores = region(source,'E'+first.line+':G'+first.line);
const before = scores.values;
scores.values = [[0,0,0]];
saved.recalculate();
assert.equal(region(saved.worksheets.getItem('JEPAfish'),'H7').values[0][0],'n.a.');
assert.equal(region(saved.worksheets.getItem('Standings'),'G'+(main.rank+6)).values[0][0],main.games-first.m.games);
scores.values = before;
saved.recalculate();
verify(saved);
if(!preview) await fs.copyFile(file,path.join(web,'Championship.xlsx'));
console.log('Verified',rows.length,'engines,',rivals.length,'opponents,',matches.length,'matches and',counts.games,'games');
