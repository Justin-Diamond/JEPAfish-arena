"""Generate the family paper from the archived edition, matched game records and grid."""
from pathlib import Path
from zipfile import ZipFile
import re,json,csv,collections,math
from html import escape
A=Path.cwd()
out=A/'public'
# Use the exact December edition as a template to retain the author's original material.
import subprocess
original=subprocess.check_output(['git','show','fe1712aa633534671952e287cf0029c69785e4f9:public/JEPAfish-Study.html'],cwd=A).decode()
archive=ZipFile(out/'minnow/study-data.zip')
def read(name):return list(csv.DictReader(archive.read('fine/'+name+'.csv').decode().splitlines()))
def file(name):return list(csv.DictReader((out/f'study-data/family-{name}.csv').read_text().splitlines()))
def load(name):return json.loads((out/name).read_bytes())
def n(x):return f'{float(x):.2f}'
def ci(x):return f'{x[0]:,.0f} ({x[1]:,.0f} to {x[2]:,.0f})'
def table(headers,rows,style=''):
 def line(row,tag):return '<tr>'+''.join(f'<{tag}>{t}</{tag}>'for t in row)+'</tr>'
 return '<div class="scroll"><table class="'+style+'"><thead>'+line(headers,'th')+'</thead><tbody>'+''.join(line(r,'td')for r in rows)+'</tbody></table></div>'
def cols(a,b):return '<div class="prose"><div>'+a+'</div><div>'+b+'</div></div>'
def page(id,title,body):return f'<section class="full experiments combined" id="{id}"><h2>{title}</h2>{body}</section>'
def note(t):return '<p class="caption">'+t+'</p>'
def split(start,end):
 i=original.index(start);return original[i:original.index(end,i+len(start))]
# Passages from the original edition. Historical tests stay distinct from released builds.
def passage(section,index):
 block=original.split('id="'+section+'">',1)[1].split('</section>',1)[0]
 return re.findall(r'<p(?: [^>]*)?>(.*?)</p>',block,re.S)[index]
def originalpage(i):
 return re.split('(?=<section class="(?:full |start-page ))',original)[i].split('</main>')[0]
def update(s,patches):
 i=iter(range(200))
 def sub(m):
  j=next(i)
  return m[1]+patches[j]+'</p>' if j in patches else m[0]
 return re.sub(r'(<p(?: [^>]*)?>).*?</p>',sub,s,flags=re.S)
grid=read('grid');rob=read('robustness');interp=read('interpretability');counts=list(range(5000,60001,5000));sizes=sorted(set(int(r['parameters'])for r in grid))
head=original[:original.index('<div class="key-results"')]
head=head.replace('Predictive learning for chess evaluation and search','Predictive learning for chess evaluation at three scales').replace('2,708','2,687').replace('79 wins, 13 draws and 8 losses','82 wins, 8 draws and 10 losses').replace('1.46 MB','1.26 MB')
head=head.replace('arena-2708','arena-2687').replace('How a 197,633-parameter chess engine uses JEPA to train its evaluator and guide alpha-beta search.', 'Predictive training for the JEPAfish family of chess evaluators, from 9,253 to 148,033 parameters.')
body=[head]
body.append('''<section class="featured-release"><h2 style="text-align:center;margin:12px 0 0;font-size:1.1em">JEPAminnow</h2>
<div class="key-results" style="margin-top:6px"><div><b>2,403</b>Estimated Arena Elo</div><div><b>9,253</b>Parameters</div><div><b>20,000</b>Training games</div><div><b>179 kB</b>Linux executable</div></div></section>
<section class="abstract"><h2>Abstract</h2>
<p><b>JEPAminnow reached 2,403 Arena Elo with 9,253 parameters and 20,000 training games.</b> It used 93.7% fewer parameters and 98% fewer training games than JEPAfish. Its matched NNUE reached 2,383 Elo. The 20-point lead was inconclusive.</p>
<p>Does predicting what a position will look like two moves later help a chess engine evaluate the board in front of it? We studied three engines in the JEPAfish family. Each uses a Joint-Embedding Predictive Architecture (JEPA) to train an efficiently updatable neural network (NNUE). Each supervised control shares its partner’s deployed network, labels, training games and search. The predictor runs only during training.</p>
<p><b>Predictive learning improved evaluation accuracy most clearly with small networks and limited data.</b> Across ten seeds, JEPAminnow, which learns without heuristic labels, reduced mean absolute error before search by 3.33 centipawns (cp). JEPAguppy, its labeled counterpart at the same size, reduced error by 3.54 cp after 10,000 games. Guppy reached 1,987 Elo versus 2,007 for its control.</p>
<p>JEPAfish earned the family’s highest Arena rating (2,687 vs 2,709 for its control). At 148,033 parameters and one million games, its error was 120.51 cp versus 120.23 cp for the matched NNUE. JEPAfish scored 47% head-to-head. The error difference was inconclusive, and all three paired Elo intervals included zero. The shared evaluator design and search account for much of the playing strength.</p></section>
<section class="mechanism"><h2>What differs between the paired engines?</h2><div class="methods"><div><h3>1 · Both learn to score positions</h3><p>Both NNUEs learn from the same position scores. In labeled pairs, both also learn concepts such as material, space, activity and king safety.</p></div><div><h3>2 · JEPA also predicts future features</h3><p>Only the JEPA model predicts board features four plies ahead. Its prediction error helps update the same NNUE weights that score the current board.</p></div></div></section>''')
def flow(title,items):
 return '<strong>'+title+'</strong>'+'<i>→</i>'.join(f'<div class="{c}"><b>{a}</b>{b}</div>' for a,b,c in items)
body.append('<figure><div class="diagram">'+flow('Training',[
 ('NNUE features','Current position','influenced'),
 ('JEPA prediction','Four plies ahead','learn'),
 ('Prediction error','Compare with actual features','learn'),
 ('Update NNUE','Adjust feature weights','influenced')
])+flow('In play',[
 ('Board','Current position','rules'),
 ('JEPA-trained NNUE','Score with updated weights','influenced'),
 ('Blend','Average with classical score','rules'),
 ('Alpha-beta','Choose a move','rules')
])+'</div><figcaption>Figure 1. The JEPA-trained NNUE keeps the updated weights. The predictor is removed before play. The matched NNUE skips the prediction task and uses the same scoring and search procedure.</figcaption></figure>')
body.append(split('<div class="paper-links"','<section class="full architecture"'))
body.append(update(originalpage(1),{0:'Chess rules specify how moves change the board. JEPAfish learns to predict the features of a future position [1]. The prediction supplies an extra training signal for the evaluator.',1:'The matched NNUE fits the same annotations and the same named concepts. Comparing equal deployed networks asks what predictive learning adds. JEPA uses extra computation and parameters during training.',3:'Like image JEPA (I-JEPA) [2] and video JEPA (V-JEPA) [3], JEPAfish uses a slowly updated target encoder. V-JEPA 2-AC [4] also receives actions. Here the model sees the present board without the intervening moves.'}))
body.append(update(originalpage(2),{0:'When alpha-beta needs a static score, JEPAfish averages the JEPA-trained NNUE score [6] [7] with a classical score for material and piece placement. Its supervised control uses exactly the same blend.',4:'For example, the evaluator assigns White a king safety value of 81.3 out of 100 after 12…Bxd7. The supervised target gives this unit a meaning, but its predicted value need not equal the hand-coded rule.'}))
def series(label):
 rows=[]
 for r in rob:
  key=label.lower()+' JEPA gain '
  rows.append([f"{int(r['games']):,}",n(r['Latent JEPA']),n(r['Latent NNUE']),n(r['Labeled JEPA']),n(r['Labeled NNUE']),n(r['latent JEPA gain mean']),n(r['labeled JEPA gain mean'])])
 return table(['Training games','Latent JEPA','Latent NNUE','Labeled JEPA','Labeled NNUE','Latent gain','Labeled gain'],rows,'tight')
body.append(page('models','3 · Three engines, three matched controls','''<p>We compare engines within a row. Moving across rows changes the training data, capacity or label policy, so a cross-row rating difference cannot isolate the training method.</p>'''+table(['JEPA / NNUE Elo','JEPA model','Parameters','Units / side','Named / side','Games','Positions'],[['2,687 / 2,709','JEPAfish','148,033','192','12','1,000,000','54,759,348'],['2,403 / 2,383','JEPAminnow','9,253','12','0','20,000','80,000'],['1,987 / 2,007','JEPAguppy','9,253','12','12','10,000','40,000']])+note('Table 1. Arena Elo is shown for each JEPA engine first and its matched NNUE second. Both share the listed parameter and training counts. Positions exclude repeated epochs.')+cols('''<h3>JEPAfish · strongest release</h3><p>Each perspective has 12 labeled units and 180 latent units. The same table supplies both perspectives. There are 768 × 192 piece-square weights, 192 biases, 384 coefficients for the score and one output bias. This gives 148,033 parameters. The Windows executable is 1,262,080 bytes.</p><p>JEPAfish and its matched NNUE start each search depth with full score bounds. We also tested a version of JEPAfish that used JEPA to select search windows during play. It reduced retries per move by 13.3% versus a fixed window, with no conclusive improvement in playing strength (Section 14).</p>
<h3>JEPAminnow · most efficient release</h3><p>All 12 units per side learn without assigned concepts. The score still comes from annotated games. Latent therefore means no heuristic labels. It does not mean fully unsupervised.</p>''','''<h3>JEPAguppy · Minnow’s interpretable cousin</h3><p>All 12 units per side receive named targets. The same labels go to its NNUE. There is no unassigned capacity. The design tests whether learning to forecast a position helps when every unit already has a job.</p><p>The two small engines share the same parameter formula, 771 × 12 + 1. The raw files contain 37,812 bytes, including fixed reporting rows. The JEPAminnow Linux executable includes the engine and weights in about 179 kB. File sizes depend on platform and compiler.</p>
<h3>What stays fixed</h3><p>Within each pair, the chess rules, search, score targets, label policy, example selection and model size match. The trained representation can change the search tree by changing its scores. No engine in these three pairs needs a prediction network at inference.</p>''')+'''<h3>Two ways to measure success</h3><p>Mean absolute error measures the distance between a neural score and an annotation. A centipawn is one hundredth of a pawn. This measure excludes the classical blend and search. Move loss would instead compare a chosen move with a stronger engine’s preferred move. Arena Elo measures the strength of the complete playing engine.</p>'''))
body.append(page('small','4 · Where the predictive task helps','''<p>At 9,253 parameters we repeated each comparison with ten paired training seeds. The two rightmost columns subtract JEPA error from the corresponding NNUE error. Positive numbers favor JEPA. All entries are centipawns.</p>'''+series('latent')+note('Table 2. Means across seeds at the same size. Each row uses the stated number of training games. The selected releases are the labeled 10,000-game model and the latent 20,000-game model.')+cols('''<h3>What labels change at 10,000 games</h3><p>Labeled JEPAguppy beat its labeled NNUE in all ten seeds by 3.54 cp on average (95% interval 2.55 to 4.53). With no labels, the mean benefit at the same count was 0.39 cp (−1.25 to +2.03).</p><p>Labels made the advantage over the matched control clearer. They also reduced the spread of JEPA error across seeds at this count, from 7.21 to 3.94 cp. A narrower spread can coexist with a larger error.</p>''','''<h3>What doubling the data changes</h3><p>At 20,000 games, latent JEPAminnow beat its NNUE in nine of ten seeds by 3.33 cp on average (1.24 to 5.42). Doubling the data reduced latent JEPA error by 74.46 cp, far more than the difference between training methods.</p><p>The labeled advantage over its NNUE was still 3.60 cp at 20,000 games. By 35,000 games it was 0.03 cp. The latent advantage remained positive through 60,000 games.</p>''')+'''<h3>Which model actually evaluated more accurately?</h3><p>Latent JEPA had lower mean error than labeled JEPA at every count tested here, including 10,000 games (243.23 vs 287.48 cp). The data support a change in the benefit of predictive training relative to its control. They do not show that adding labels lowered absolute error in this smallest network, or that more games taught it the exact same concepts.</p>'''+note('Intervals in this table’s comparisons use variation across training seeds on a common evaluation set. They do not include uncertainty from choosing the dataset or searching over configurations.')))
def cell(s,color,selected=False):
 edge=' release-point' if selected else ''
 return f'<span class="cell{edge}" style="background:{color}">{s}</span>'

def tint(value,maxval,a,b):
 t=min(1,abs(value)/maxval)**.72
 return '#'+''.join(f'{round(250+(v-250)*t):02x}' for v in (a if value>=0 else b))
def heat(vals):return table(['Parameters']+[str(i//1000)+'k' for i in counts],[[f'{size:,}']+row for size,row in zip(sizes,vals)],'heat')
def signed(v):return f'{v:+.2f}'.replace('-','−') if abs(v)>=.005 else ('−.00' if v<0 else '+.00')
def gridpage(labeled):
 title='Labeled' if labeled else 'Latent'
 data={(int(r['parameters']),int(r['games'])):r for r in grid if int(r['labeled'])==labeled}
 assert len(data)==96
 err=[];gap=[];wins=0;clear=0
 for size in sizes:
  e=[];d=[]
  for count in counts:
   r=data[size,count];v=float(r['JEPA_MAE_cp']);u=float(r['supervised_minus_JEPA'])
   selected=size==9253 and count==(10000 if labeled else 20000)
   e.append(cell(n(v),tint(v-142,138,(250,178,94),(255,250,228)),selected))
   sig=float(r['lower95'])*float(r['upper95'])>0
   d.append(cell(signed(u)+('*' if sig else ''),tint(u,5.8,(102,193,149),(237,132,136)),selected))
   wins+=u>0;clear+=u>0 and sig
  err.append(e);gap.append(d)
 text='Every unit in the 9,253-parameter row has a named target. Larger rows retain 12 named units per side and add latent capacity.' if labeled else 'All units learn without assigned chess concepts. Both engines still receive the same position scores.'
 t='<p>'+text+' Each column is the number of games used for training. Each row is the number of deployed parameters.</p>'
 t+=note('Outlined cells mark '+('JEPAguppy · 9,253 parameters · 10,000 games' if labeled else 'JEPAminnow · 9,253 parameters · 20,000 games')+' at seed 42.')
 t+='<h3>JEPA evaluation error by number of training games · cp, lower is better</h3>'+heat(err)
 t+='<h3>NNUE error minus JEPA error by number of training games · cp</h3>'+heat(gap)
 t+=note('Green (+) favors JEPA. Red (−) favors supervised NNUE. * The paired 95% interval across held-out games excludes zero. Small differences can round to zero. No adjustment for multiple comparisons.')
 t+=cols(f'<h3>Across 96 comparisons</h3><p>JEPA scored lower error in {wins} cells. In {clear}, the paired interval favored JEPA. These counts summarize one seed per cell. Repeated training runs can change the ranking.</p>',('<h3>Where labels helped the comparison</h3><p>At 5k and 10k games JEPA beat its labeled NNUE at all eight widths. In the smallest row its advantage faded after 15k for this seed. The ten-seed means give a more stable picture.</p>' if labeled else '<h3>Why select 20k games?</h3><p>At 9,253 parameters the single-seed advantage turns positive at 20k and persists through 60k. At 18,505 parameters and 10k games the improvement reaches 7.57 cp. The largest observed cell is exploratory.</p>'))
 return page(title.lower(),('6' if labeled else '5')+' · '+title+' models across the training grid',t)
body.extend([gridpage(0),gridpage(12)])
best={(int(r['Parameters']),int(r['Training games'])):r for r in read('best')}
legend={'Latent JEPA':('J','#94d3b4'),'Latent NNUE':('N','#f1a4a7'),'Labeled JEPA':('J+','#d8edcf'),'Labeled NNUE':('N+','#f8d3c4')}
vals=[];nums=[]
for size in sizes:
 row=[];scores=[]
 for k in counts:
  r=best[size,k];tag,col=legend[r['Lowest error']]
  chosen=size==9253 and k in (10000,20000)
  row.append(cell(tag+('*' if r['Interval includes zero']=='False' else ''),col,chosen))
  scores.append(cell(n(r['MAE cp']),tint(float(r['MAE cp'])-143,125,(251,194,114),(249,243,218)),chosen))
 vals.append(row);nums.append(scores)
body.append(page('winners','7 · Which of the four designs scored best?', '''<p>Each cell compares two training methods and two labeling policies at the same model size and number of games. The winner has the lowest mean absolute error on the 2,000 held-out games. Outlines mark the size and training counts used for Guppy and Minnow. The entries show which model won there.</p>
<h3>Best model by number of training games</h3>'''+heat(vals)+note('J = latent JEPA. J+ = labeled JEPA. N = latent NNUE. N+ = labeled NNUE. * The interval for the observed lead over the runner-up excludes zero, before accounting for model selection.')+'<h3>Winning error by number of training games · cp</h3>'+heat(nums)+cols('<h3>How often did each win?</h3><p>Latent JEPA won 38 cells and latent NNUE won 37. Labeled JEPA won six and labeled NNUE won 15. A narrow win counts as often as a large one. The models share data, so these outcomes are correlated.</p>','<h3>Guppy and Minnow</h3><p>At 9,253 parameters and 10k games, latent NNUE won (245.55 cp). Guppy beat its labeled control. At 20k games, Minnow’s latent JEPA design won (169.34 cp). Both results use seed 42.</p>')+note('Tables 3–7. Each training run used four sampled positions per game and ten epochs. The grid contains 8 sizes × 12 training counts × 2 labeling policies × 2 training methods = 384 runs at seed 42. Full results and paired intervals are in the study data.')))
def bounds(r,key):
 return n(r[key+' mean'])+' ['+n(r[key+' low95'])+', '+n(r[key+' high95'])+']'
body.append(page('seeds','8 · Does the effect survive retraining?', '''<p>We repeated the smallest model across seeds 42–51. Each row pairs JEPA with supervised NNUE within the same labeling policy. A positive gain means JEPA reduced error. Brackets show 95% intervals over the ten paired training runs.</p>'''+table(['Training games','Latent gain in cp [95%]','Wins / 10','Labeled gain in cp [95%]','Wins / 10'],[[f"{int(r['games']):,}",bounds(r,'latent JEPA gain'),int(float(r['latent JEPA gain positive_seeds'])),bounds(r,'labeled JEPA gain'),int(float(r['labeled JEPA gain positive_seeds']))]for r in rob],'tight')+'''<h3>How costly are 12 named units per side?</h3>'''+table(['Parameters','Named share','5–15k games','50–60k games','All counts','Labeled wins / 12'],[[f"{int(r['parameters']):,}",f"{100*float(r['labeled fraction']):.1f}%",n(r['mean 5K–15K cp']),n(r['mean 50K–60K cp']),n(r['mean label cost cp']),r['labeled wins']]for r in interp],'tight')+note('The second table subtracts latent JEPA error from labeled JEPA error at seed 42. Negative values favor labeling. We average the differences across the specified training counts.')+cols('''<h3>Scarce capacity</h3><p>At 9,253 parameters every feature has a target in the labeled model. The mean cost was 23.01 cp. At 18,505 parameters, half the features remain latent and the mean cost shrank to 5.95 cp.</p>''','''<h3>Interpretability</h3><p>At 74,017 parameters the average cost was 0.11 cp. The sign varies with training count. At larger sizes a readable evaluation can be worth this small tradeoff. We find no universal cutoff.</p>''')))
def contrast_chart():
 # Shared axis in centipawns, positive means lower MAE under predictive training.
 svg=['<figure><svg role="img" aria-label="Predictive training gain and paired seed intervals by training game count" viewBox="0 0 680 356" xmlns="http://www.w3.org/2000/svg" style="width:100%;font:12px Arial,sans-serif">']
 def label(x,y,t,c='#29231c',a='middle'):
  svg.append(f'<text x="{x}" y="{y}" text-anchor="{a}" fill="{c}">{t}</text>')
 def line(x,y,xx,yy,c,w=1):
  svg.append(f'<line x1="{x}" y1="{y}" x2="{xx}" y2="{yy}" stroke="{c}" stroke-width="{w}"/>')
 def Y(v):return 220-29*v
 for v in range(-2,7):
  y=Y(v)
  label(35,y+4,f'{v:+d}' if v else '0')
  line(55,y,666,y,'#665e53' if v==0 else '#ded8ce',1.4 if v==0 else 1)
 label(28,18,'cp')
 selections=[]
 for dx,key,col in [(-6,'labeled','#a66208'),(6,'latent','#12675c')]:
  label(230+dx*23,20,key.title()+' JEPA vs matched NNUE',col,'start')
  last=None
  for i,r in enumerate(rob):
   x=80+i*51+dx
   v,l,h=[Y(float(r[key+' JEPA gain '+k])) for k in ('mean','low95','high95')]
   if last:line(*last,x,v,col,1.5)
   last=(x,v)
   line(x,h,x,l,col,1.4)
   for z in [h,l]:line(x-3,z,x+3,z,col,1.4)
   svg.append(f'<circle cx="{x}" cy="{v}" r="3.9" fill="{col}" stroke="white" stroke-width=".8"/>')
   if (key,int(r['games'])) in [('labeled',10000),('latent',20000)]:
    selections.append((key,x,v,col,n(r[key+' JEPA gain mean'])))
   if dx<0:label(x+6,305,str(int(r['games'])//1000)+'k')
 for key,x,y,col,gain in selections:
  guppy=key=='labeled'
  name,tx,ty=('JEPAguppy',97,56) if guppy else ('JEPAminnow',334,66)
  line(x-5 if guppy else x+6,y-7,tx if guppy else tx-25,ty+19,col,1.5)
  svg.append(f'<circle cx="{x}" cy="{y}" r="7.5" stroke="white" stroke-width="4" fill="none"/><circle cx="{x}" cy="{y}" r="7.5" stroke="{col}" stroke-width="2.4" fill="none"/>')
  svg.append(f'<rect x="{tx-48}" y="{ty-14}" width="96" height="33" rx="4" fill="white" stroke="{col}"/><text x="{tx}" y="{ty-1}" text-anchor="middle" fill="{col}" font-weight="bold">{name}</text>')
  label(tx,ty+13,'+'+gain+' cp',col)
 label(360,333,'Number of games used for training')
 return ''.join(svg)+'</svg></figure>'
body.append(page('crossover','8.1 · When does predictive training help?', '''<p>At the same 9,253 parameters, does predictive training help more when all features have a name, or when all are latent? Each point compares JEPA to the supervised model with the same label policy. Values above zero favor predictive training.</p>'''+contrast_chart()+note('Figure 4. Mean reduction in centipawn error over ten paired seeds. Vertical lines show 95% intervals across seeds. Rings mark the released configurations at 10k games with labels and 20k without. The two series are offset for readability.')+cols('''<h3>5,000 to 10,000 games</h3><p>At 10,000 games the labeled gain exceeded the latent gain by 3.15 cp (95% interval 1.57 to 4.73). This is the motivation for Guppy as an interpretable example. The latent models still made better absolute predictions.</p>
<h3>15,000 to 25,000 games</h3><p>Both training comparisons favored JEPA. At 20,000 games labeled JEPA gained 3.60 cp and latent JEPA gained 3.33 cp. Their difference of 0.27 cp was inconclusive (−2.53 to +3.06).</p>''','''<h3>30,000 to 60,000 games</h3><p>At every measured count in this range the latent gain exceeded the labeled gain. At 30,000 the difference was 2.68 cp (1.27 to 4.10). At 60,000 it was 1.88 cp (1.26 to 2.50).</p>
<h3>Why the crossover matters</h3><p>These are paired differences in gains. We cannot infer a precise threshold between sampled counts. Nested training sets share games, and the intervals have no correction for testing multiple counts.</p>''')))

decode=read('decoding');rows=[]
for key in ['random','latent JEPA','latent NNUE','labeled JEPA','labeled NNUE','self-supervised JEPA']:
 r=next(x for x in decode if x['encoder']==key and x['training_games']=='20000')
 rows.append([key]+[f'{float(r[c]):.3f}' for c in ['Material','Space','Activity','King safety','mean_R2']])
body.append(page('probes','9 · Do latent units recover chess concepts?', '''<p>We tested whether a simple linear model could read specific concepts from the learned features. A higher R² means that the readout explained more of the variation in that target. Four examples and the mean over all 12 are shown below.</p><h3>Concept decoding at 9,253 parameters and 20,000 games</h3>'''+table(['Features','Material','Space','Activity','King safety','Mean R²'],rows,'tight')+cols('<h3>Evidence for representation learning</h3><p>Latent JEPA reached a mean R² of 0.250 compared with 0.142 for random features. The latent NNUE reached 0.244. Both score-trained networks made some chess information easier to read.</p>','<h3>Limits of the evidence</h3><p>Labeled JEPA reached 0.627. The latent result does not establish that specific neurons discovered the same twelve heuristics. A linear readout may combine signals from many units.</p>')+'<h3>Frozen representations · evaluation error before search</h3>'+table(['Training games','Frozen JEPA','Frozen random','Random minus JEPA [95%]'],[[f"{int(r['games']):,}",n(r['JEPA_frozen_cp']),n(r['random_frozen_cp']),n(r['random_minus_JEPA'])+' ['+n(r['lower95'])+', '+n(r['upper95'])+']']for r in read('frozen')],'tight')+note('Frozen means the feature weights stop changing before a separate linear score readout is fitted. Only that final readout sees score targets. The random comparison uses the same readout procedure.')+'''<p>From 40k through 60k games the frozen JEPA features consistently beat random features. At 60k, frozen JEPA still had 322.11 cp error compared with 147.31 cp for joint latent training across seeds. The score objective remains important.</p>'''))
body.append(originalpage(9).split('<h3>Separate 20 ms test')[0].replace('6 · How much','10 · How much').replace('Every model has 197,633 parameters, including its four-ply predictor.','Every evaluator has 148,033 parameters. The additional 49,600 training parameters are discarded for deployment.')+'</section>')
body.append(page('limits','11 · How small can the evaluator get?', '''<p>To isolate the cost of further compression, we reduced each perspective from 12 units to four. The new network has 3,085 learned parameters. Each model trained on the same 20,000 games. The four labels were material, space, activity and king safety.</p>'''+table(['Model','Units / side','JEPA cp','NNUE cp','NNUE − JEPA'],[['Latent','12','168.77','172.10','+3.33'],['Latent','4','235.74','236.83','+1.10'],['Labeled','12','212.18','215.78','+3.60'],['Labeled','4','268.24','269.29','+1.05']])+note('Ten-seed averages. All four small pairs show a descriptive mean gain. Differences are computed before rounding.')+cols('''<h3>Where compression breaks down</h3><p>Removing eight of 12 units per side saved two thirds of the learned parameters. It raised latent JEPA error by 66.97 cp. The increase for the labeled model was 56.06 cp. This loss of capacity outweighed the small benefit of changing training methods.</p>''','''<h3>Why Minnow?</h3><p>At 12 latent units, increasing the sample from 20k to 25k games saved about 14 cp. From 25k through 60k the remaining gain was about 7 cp. The release favors a low data budget and strong measured play. It is not a universal optimum.</p>''')+'''<h3>Earlier small-model tests · separate from Main Arena Elo</h3>'''+table(['Design','Training games','vs SF 2000','vs matched NNUE','Local Elo'],[['4 labeled · JEPA','20,000','55.5%','50%','2,035'],['4 labeled · NNUE','20,000','54%','—','2,031'],['4 latent · JEPA','20,000','61.5%','38%','2,075'],['4 latent · NNUE','20,000','70%','—','2,154']])+note('Each three-player fit uses a single Stockfish 17.1 opponent set to 2,000. Its rating is a local reference. These four-unit runs do not enter the main ratings.')+cols('''<h3>What search changes</h3><p>The four-unit latent JEPA lost its direct match despite a small mean gain in evaluation accuracy. At 12 units, the 20k latent JEPA and NNUE scored 90% and 88% against the 2,000 setting. The engine’s search and classical score remain important at every size.</p>''','''<h3>Why use a larger field?</h3><p>Earlier matches against the 2,000 and 2,500 settings placed Minnow at 2,522 and its control at 2,511 on a local scale. Two configurations of one engine give a limited view of opponent diversity. We use the broader CCI-aligned estimates below.</p>''')))
body.append(page('protocol','12 · Measuring the contribution of JEPA','''<p>The question for each pair is whether adding a predictive training task improves the resulting evaluator. In all three pairs, we remove the training predictor before play. We match the numerical score targets, number of labeled units, network width, data and search within each pair.</p>'''+table(['Pair','Score targets','Heuristic targets','Live predictor','Parameters'],[['JEPAfish','Both','12 per side','Neither','148,033'],['JEPAminnow','Both','None','Neither','9,253'],['JEPAguppy','Both','12 per side','Neither','9,253']])+cols('''<h3>What the comparison isolates</h3><p>The JEPA arm adds masked prediction and a penalty for features with little variation. Both change the weights that encode the current board. The comparison measures their combined effect. At inference the same board operations produce a score for either member of the pair. Training requires extra resources, so equal model sizes do not mean equal training costs.</p>
<h3>Data and selection</h3><p>The small-model grid draws from annotated April 2016 Lichess games. Four sampled positions from each game enter the small-model training recipe. The same 2,000 separate games provide the evaluation set. One grid seed identifies candidate configurations, and ten seeds test reproducibility at the smallest width.</p><p>JEPAfish uses many more positions per game and a different sampling protocol. Its 106,199 validation positions also guide checkpoint selection. Across-scale comparisons are descriptive. They cannot isolate the contribution of game count alone.</p>''','''<h3>Pairing the games</h3><p>Each engine plays its matched control and the same 17 external entries. Every matchup uses 50 openings with colors reversed, for 100 games per opponent. The clock is 60 seconds plus 600 ms per move. Workers use one thread and a 16 MiB hash where supported. The flag tolerance is 250 ms.</p><p>That yields 1,800 games per engine and 3,500 distinct games per pair. We reuse the same 136 external pairings in each fit. There are no cross-family games in these three comparisons.</p>
<h3>Making the ratings comparable</h3><p>We fit the complete 19-player pool separately for each pair and align the mean of five references to the Computer Chess Index [18]. The displayed external field comes from the JEPAfish fit. The two small pairs leave those external ratings unchanged.</p>''')+'''<h3>How much uncertainty remains?</h3><p>We resample 50 opening pairs together across opponents 5,000 times. Intervals describe sensitivity to openings, conditional on the fitted engine and reference scale. They exclude hardware effects, calibration uncertainty and variation across training seeds. The games use one checkpoint per player (seed 42). A narrower evaluation interval need not imply a narrow playing-strength interval.</p>'''))
guppy=load('guppy/results.json')
minnow=load('minnow/results.json')
field=load('arena384/family-field.json')
fish=next(r for r in field['rows'] if r['name']=='JEPAfish 384 (1M)')
net=next(r for r in field['rows'] if r['name']=='Benchmark NNUE 384 (1M)')
def fromrow(r):return dict(r,elo=[r['estimate'],*r['openingCI']])
contrast=field['poolGaps']['jepaVsNnue']
direct=next(r for r in file('opponents') if r['opponent']=='NNUE Benchmark')
score=[float(direct[k]) for k in ('score_pct','lo95','hi95')]
assert score==[47,40.5,53] and fish['elo']==2687 and net['elo']==2709
families=[('JEPAfish',[fromrow(fish),fromrow(net)],[contrast[k] for k in ('delta','lo','hi')],dict(w=direct['wins'],d=direct['draws'],l=direct['losses'],score=score)),('JEPAminnow',minnow['players'],minnow['gap'],minnow['matches'][0])]
if guppy:families.append(('JEPAguppy',guppy['players'],guppy['gap'],guppy['matches'][0]))
rows=[]
for title,pair,gap,m in families:
 for j,p in enumerate(pair):
  assert p['w']+p['d']+p['l']==1800
  rows.append([title if not j else ('NNUE Benchmark' if title=='JEPAfish' else 'NNUE '+title[4:].capitalize()+' Benchmark'),ci(p['elo']),p['w'],p['d'],p['l'],f"{(p['w']+p['d']/2)/18:.2f}%"])
matches=[[title,m['w'],m['d'],m['l'],f"{m['score'][0]:g} ({m['score'][1]:g} to {m['score'][2]:g})",ci(gap)]for title,pair,gap,m in families]
extra='<h3>JEPAguppy · pending</h3><p>The final field ratings, paired Elo interval, direct score and win–draw–loss records will complete this section and 13.3. The evaluation results are complete. The interpretation in Section 14 and the abstract will be checked against the match results.</p>'
if guppy:
 gap=guppy['gap']
 extra=f'''<h3>JEPAguppy</h3><p>After 10,000 games, Guppy had 3.54 cp lower evaluation error than its matched NNUE. Its field rating was {abs(gap[0]):.1f} Elo {'higher' if gap[0]>0 else 'lower'}. The paired interval {'includes zero, leaving playing strength unresolved' if gap[1]<=0<=gap[2] else 'excludes zero for this checkpoint and opening set'}.</p>'''
body.append(page('arena','13 · Main Arena results','''<p>The results below compare complete engines. Each entry has 1,800 games. The 95% intervals measure variation across the openings. Each pair’s difference is calculated before rounding.</p>'''+table(['Engine','Arena Elo [95%]','Wins','Draws','Losses','Score'],rows)+'''<h3>Direct games and field differences · JEPA perspective</h3>'''+table(['Model','W','D','L','Points / 100 [95%]','Elo difference [95%]'],matches)+note('The head-to-head and field fits can point in different directions. A pair’s 100 direct games account for only one of its 18 matchups. A positive Elo difference favors the JEPA engine.')+cols('''<h3>JEPAfish</h3><p>JEPAfish placed 12th of 19. Its NNUE finished 11th. The supervised engine led by 22 Elo. The interval for the JEPA difference spans −54 to +9. The 0.28 cp error difference also spans zero (−0.36 to +0.91).</p>
<h3>JEPAminnow</h3><p>The two 9,253-parameter latent engines scored 49–51 in their direct match. Across the field, Minnow led by 20 Elo. The paired interval from −16 to +55 leaves the Elo effect unresolved. Its ten-seed improvement in evaluation error is more precise.</p>''',extra+'''<h3>A separate search experiment</h3><p>A separate version of JEPAfish used a 49,600-parameter predictor to adjust the search window. Against a fixed ±40 cp window, it reduced retries per move by 13.3% (95% interval 12.2–14.4%). It scored 48.85% in 1,000 games (95% interval 46.9–50.9%). The match showed no clear gain or loss in playing strength. Section 14 gives the full results.</p>''')))
body.append(page('discussion','16 · What the results establish',cols('''<h3>When predictive training helped</h3><p>Predictive representation learning provided a modest, statistically supported improvement in evaluation accuracy at specific training scales, with no additional inference cost. Guppy gains 3.54 cp over its labeled control. Minnow gains 3.33 cp over its latent control. Each prediction network can be removed without changing the cost of scoring a position.</p>
<p>On the labeled grid the advantage was broad at 5k and 10k games. At 9,253 parameters the ten-seed latent advantage became clearer at 15k and remained positive through 60k. The data identify promising regions rather than a sharp boundary.</p>
<h3>When the baseline caught up</h3><p>At one million games and 148,033 parameters we found no evidence of better evaluation or stronger play from the additional training objective. The same full-bounds search and evaluator size make this a test of the training recipe. The handling of score labels and future features still differs between the small and large experiments.</p>
<h3>How much is NNUE?</h3><p>The supervised controls share the compact network, piece-square features and search. A model’s absolute rating cannot be credited to predictive training. The relevant quantity is the paired difference. The control’s 2,383 Elo at Minnow size is itself evidence of the efficiency of this architecture.</p>''','''<h3>Interpreting the label effect</h3><p>Labeled units let a reader inspect chess concepts directly. Under a tight feature budget, the same constraint can leave less freedom to optimize the score. A small network can therefore gain more from predictive training relative to a labeled control while giving worse scores than a model with no labels.</p><p>At 10k training games the latent JEPA mean was 44.24 cp lower than the labeled mean. By 60k games the gap fell to 13.42 cp. With wider evaluators the interpretability tradeoff was smaller again. The evidence does not show that unlabeled units reconstructed all the same heuristics.</p>
<h3>Which release to choose</h3><p>Choose JEPAfish for the highest tested playing strength among these JEPA models. Choose Minnow for the most playing strength retained with the smallest practical network and little data. Choose Guppy to study explicit concepts at the same width on half as many games.</p>
<h3>What to test next</h3><p>The grid informed model selection, and the ten-seed runs share an evaluation set. A stronger replication would preregister a few widths and sample counts, train on a later month, reserve a separate test set, and play multiple checkpoints at identical time controls.</p>''')+note('All neural error comparisons are within a common evaluation protocol for the pair. The study does not establish a public size record or a universal advantage for JEPA.')))
body.append(originalpage(12))
body.append(page('standings','13.1 · Main Arena standings','''<p>JEPAfish placed 12th of 19 in a 17,100-game round robin. Each entry played all 18 opponents. Ratings are aligned to the long-clock Computer Chess Index. Parentheses give the 95% opening interval.</p>'''+table(['Rank','Engine','Arena Elo [95%]','W','D','L','Score'],[[r['rank'],escape(r['engine']),ci(list(map(float,[r['estimate'],r['opening_lo95'],r['opening_hi95']]))),r['w'],r['d'],r['l'],r['scorePct']+'%'] for r in file('field')],'tight')+cols('''<h3>Rating alignment</h3><p>We fit a logistic model with draws worth half a point. We then shift all ratings by one constant to match the five CCI reference engines on average. The shift preserves all fitted differences. These ratings are engine estimates at this clock, not human federation ratings.</p>''','''<h3>Separate comparison pools</h3><p>Replacing the JEPAfish pair with Minnow or Guppy produces a complete, separately aligned tournament. The leaderboard shows those four additional ratings beside this field. Engines from different pairs did not play each other.</p>''')+note('<a href="./?leaderboard=1">Arena standings</a> · <a href="./study-data/family-field.csv">Download table</a> · <a href="./?games=">Game archive</a>')))
body.append(page('opponents','13.2 · JEPAfish against each opponent','''<p>JEPAfish scored 707 of 1,800 points (39.28%), with 643 wins, 128 draws and 1,029 losses. Follow an opponent’s name to replay the 100 games. All scores are from JEPAfish’s perspective.</p>'''+table(['Opponent','Arena Elo','W','D','L','Score','95% interval'],[[f"""<a href="{r['game_list']}">{escape(r['opponent'])}</a>""",f"{float(r['estimated_elo']):,.0f}",r['wins'],r['draws'],r['losses'],r['score_pct']+'%',r['lo95']+'–'+r['hi95']+'%'] for r in file('opponents')],'tight')+cols('''<h3>The matched comparison</h3><p>In <a href="./?games=1135">100 games against the matched NNUE</a>, JEPAfish scored 47% (40.5–53%). The 22-point field deficit also has an interval crossing zero. The long-clock comparison leaves the strength difference unresolved.</p>''','''<h3>Reference points</h3><p>JEPAfish scored 86% against <a href="./?games=981">Stockfish 19 set to 2,400</a>. It scored 69% against Leela Chess Zero. A strength setting is not a measured rating. We use all opponents for the estimate.</p>''')+note('<a href="./study-data/family-opponents.csv">Head-to-head data</a> · <a href="./?games=1135">Matched NNUE games</a> · <a href="./?openbench=1">OpenBench downloads</a>')))
def record(study,opp,who):
 if study is None:return 'Pending'
 t=next(t for t in study['matches'] if t['opponent']==opp and t['player']==study['players'][who]['name'])
 return f"{t['w']}–{t['d']}–{t['l']}"
rows=[]
for t in minnow['matches'][1::2]:
 opp=t['opponent'];rows.append([escape(opp)]+[record(s,opp,k)for s in (minnow,guppy)for k in (0,1)])
body.append(page('smallresults','13.3 · Minnow and Guppy against the field','''<p>Each cell gives wins, draws and losses for the column engine against the named opponent. Each column covers 1,700 games here and 100 games against the paired engine in Section 13.</p>'''+table(['External engine','JEPAminnow','Minnow NNUE','JEPAguppy','Guppy NNUE'],rows,'tight')+cols('''<h3>Matched schedules</h3><p>Each family member plays its own NNUE and the same external engines. A win against a different family member is never added to the fit. We preserve opening identity when resampling, so the interval for the paired gap can be narrower than the separate rating intervals.</p>''','''<h3>Replication data</h3><p>The <a href="./minnow/study-data.zip">small-model study archive</a> contains the complete error grids, ten-seed tables, decoding analysis, frozen controls and earlier matches. The links below provide the main matched-pair PGNs.</p>''')+note('<a href="./minnow/games.pgn.gz">Minnow games</a> · <a href="./guppy/games.pgn.gz">Guppy games</a> · <a href="./?leaderboard=1">Inspect the six engines</a>')))
retry=load('study-data/retry-1000.json')
assert (retry['wins'],retry['draws'],retry['losses'])==(211,555,234)
policies={r['name']:r for r in load('arena384/family-field.json')['variants'] if r.get('archivedPolicy')}
body.append(page('design','14 · Using JEPA to adjust search windows',"""
<p><b>Released JEPAfish uses JEPA only during training.</b> Its 148,033-parameter evaluator scores positions during ordinary alpha-beta search. Each new depth starts with full score bounds. The released engine makes no live forecast and uses no learned search window.</p>
<h3>How the experimental version used JEPA</h3>
<p>We tested a separate version of JEPAfish with the same evaluator weights and a 49,600-parameter predictor. This brought the total to 197,633 parameters, a 33.5% increase. Once per turn, it forecast how the board features might change over the next four plies. From depth four onward, that forecast selected a window of ±20, ±40 or ±60 centipawns around the previous score. It never added points to a move.</p>
<p>The control used the same evaluator and a fixed ±40 cp window. Both engines repeated the search with full bounds when the score fell outside the window. The experiment tested whether choosing the width saved retries and whether that translated into stronger play.</p>
<h3>Fewer retries, no clear change in strength</h3>
"""+table(['Search method','Moves','Retries','Retries per move','Mean depth'],[[title,f"{r['moves']:,}",f"{r['retries']:,}",f"{r['retries']/r['moves']:.3f}",f"{r['depth']/r['moves']:.2f}"] for title,r in [('Live predictor',retry['totals']['dev']),('Fixed ±40 cp',retry['totals']['base'])]],'tight')+"""
<p>In <a href="./study-data/retry-1000.json">1,000 games at 60 + 0.6</a>, predictive windows reduced retries per move by 13.3% (95% interval 12.2–14.4%). Both engines averaged about 1.08 seconds per move and reached nearly identical depths.</p>
<p>The predictor won 211 games, drew 555 and lost 234. Its 48.85% score (95% interval 46.9–50.9%) is compatible with a small loss or a small gain. The match did not establish an Elo advantage or penalty. Given the extra parameters and uncertain playing benefit, we stopped developing the live predictor and left it out of the final engine.</p>
<h3>Two other variants without reply search</h3>
<p>Searchless scores the position after each legal move. Oracle forecasts the features two, four, six, eight, ten and twelve plies beyond each candidate and averages the six neural scores. Both blend the neural score with material and piece placement. Neither examines an opponent’s replies.</p>
"""+table(['Archived variant','Parameters','Arena Elo [95%]','Wins','Draws','Losses'],[[f'<a href="./?leaderboard=1&amp;profile={name.lower().replace(" ","-")}">{name}</a>',f"{r['parameters']:,}",f"{r['elo']:,} [{r['eloLo']:,}–{r['eloHi']:,}]",r['w'],r['d'],r['l']] for name,r in policies.items()],'tight')+note('Each variant played 1,700 games against 17 external opponents at 60 + 0.6. These archived estimates use the earlier CCI-aligned field. They do not affect the main standings or isolate the effect of JEPA training.')))
forecast=originalpage(8).replace('5.2 · What did the predictor learn?','9.1 · What did the training predictor learn?').replace('Tiny NNUE Benchmark','NNUE Benchmark').replace('Could search use a cheaper signal?','Search window experiment')
body.append(forecast.replace('A head-to-head match under identical budgets could test whether the learned predictor triggers fewer retries than this rule.', 'This retrospective analysis compared two signals. The match in Section 14 used a fixed window as its control.'))
decision=originalpage(11).replace('8 · Reading a decision in the Arena','15 · Reading a decision in the Arena').replace('9 · Conclusions and research roadmap','Research roadmap').replace('Figure 7. OpenBench','Archived example. OpenBench').replace('In the Arena,','In this archived example,')
roadmap=update(decision,{4:'AlphaZero combined learned evaluation with Monte Carlo tree search [12]. RePAIR reconstructed missing positions from game context [13]. Here, forecasting future features changes the weights of an NNUE. Alpha-beta still chooses moves.',5:'JEPAfish labels 12 features per side, letting players and researchers track concepts such as king safety. At a smaller scale, compare the labeled and latent versions with equal training data before deciding how much accuracy to exchange for interpretability.',6:'The questions below concern the evaluator and its training. A new test should hold the search implementation and training examples fixed.',8:'Test two, four, six and eight plies at equal model size. Vary search depth independently.',9:'Repeat the frozen-feature experiment at larger widths and fit the value head on new games.',10:'Vary training data, learning rates, explicit heuristics and thinking time. Repeat with fresh openings and multiple seeds to compare Elo and time per move.'})
body.append('<section class="full experiments combined" id="dashboard">'+"""<h2>15 · Three upsets at 60 + 0.6</h2>
<p>For each release we selected its highest-rated opponent beaten at least once. Ratings come from each event’s own field. In particular, Leela’s rating differs slightly between events. The diagrams on the next page show the final moves of these three games and five other wins.</p>
<h3>JEPAfish against Weiss 2 · Game 93</h3><p>Black already has a queen on c1. Why spend a move making another? After 48…d1=Q, White can take the original queen, but the new one takes its place with checkmate to follow on a1. This was JEPAfish’s only win in 100 games against Weiss, with 15 draws.</p>
<h3>JEPAminnow against Leela Chess Zero · Game 14</h3><p>Black plays 53…Rd1. White tries 54.g4, moving the pawn two squares. Only on this turn can Black take it en passant. The pawn lands on g3 with check, and 55.Kh3 leaves the king on the same file as the rook’s mating square. Minnow won 19 games and drew eight.</p>
<h3>JEPAguppy against Stockfish 19 · Game 31</h3><p>Stockfish played at its 2,400 setting. With 37.Bf7+ Guppy attacks both king and rook. After taking the rook it brings its own rook to the fifth rank. Black’s pawn reaches f2, one step from promotion, but 40.Rxh5 ends the game. Guppy won once, drew four and lost 95.</p>
<h3>What can we learn from a single move?</h3>
<p>An earlier 60 + 0.6 game against Leela illustrates how to separate the evaluator’s contribution from search. White offered a knight on e4 to draw a pawn off the d-file. Accepting the sacrifice opened the file for a forcing queen exchange and mate. The searchless player scored the position after the offer without examining the reply.</p>
<p>"""+passage('design',6)+"""</p>
<p>Both the fixed-window search and a separately supervised evaluator found the move at depth two. The live predictor had selected the default ±40 cp window. The tactic illustrates the value of checking replies, while leaving the role of predictive training unresolved.</p>
<p>These games illustrate tactical play by the complete engines. They cannot isolate the effect of predictive training. The paired results in Section 13 use all games.</p>
<h2 id="roadmap">Research roadmap</h2>"""+roadmap.split('<h2 id="roadmap">Research roadmap</h2>')[1])
from best_games import panel
gallery=json.loads(Path('best-games-long.json').read_text())[:5]+json.loads(Path('small-wins.json').read_text())
for game in gallery:
 game['opponent']={'Lc0 0.32.1':'Leela Chess Zero','Stockfish 19 (2400)':'Stockfish 19 · 2,400 setting'}.get(game['opponent'],game['opponent'])
body.append('<section class="full best-gallery" id="best-games"><h2>15.1 · Best games in the Main Arena</h2>'+note('All eight wins were played at 60 + 0.6. Opponents are ordered by Arena Elo in the corresponding event. Records give wins, draws and losses for the featured engine across all 100 games.')+''.join(panel(g) for g in sorted(gallery,key=lambda g:-g['elo']))+'</section>')
body.append(original[original.index('</main>'):])
s='\n'.join(body)
s=re.sub(r'<a href="[^"]*test=632[^"]*">the same board</a>', 'the same board', s)
s=s.replace(' and <a href="./study-data/flagship-ladder.json">calibration matches</a>', '')
# Arrange the complete paper once for print, web and editable editions.
styles="""<style>
main .heat{table-layout:fixed;width:100%;border-collapse:separate;border-spacing:1px;font-variant-numeric:tabular-nums}
main .heat :is(td,th){padding:0;text-align:center;vertical-align:middle;font:12px/1.25 Arial,sans-serif;white-space:nowrap}
main .heat :is(th,td):first-child{width:9%;text-align:left;font-weight:600}
main .heat th{padding:6px 0}
main .heat .cell{display:block;padding:7px 0;line-height:1.3}
main .heat .release-point{box-shadow:inset 0 0 0 1.5px #282219;font-weight:700}
main .contents{max-width:900px;margin:14px auto 0}
main .contents h2{font:700 18px Georgia;text-align:center;margin:0 0 9px}
main .contents .index-pair{display:grid;grid-template-columns:1fr 1fr;gap:30px}
main .contents p{margin:0}
main .contents a{display:flex;align-items:baseline;gap:5px;text-decoration:none;color:#342f28;font:14px/1.6 Arial,sans-serif}
main .contents a:hover{text-decoration:underline}
main .contents a:after{content:'';flex:1;border-bottom:1px dotted #bdaf98}
main .contents b{color:#834903;order:1}
@media screen and (max-width:850px){main .heat{min-width:745px}main .contents .index-pair{display:block}}
@media print{
 main .heat :is(th,td){font-size:8pt}
 main .heat .cell{padding:3pt 0}
 main .heat .release-point{box-shadow:none;outline:1.2pt solid #29231c;outline-offset:-1.2pt}
 main .contents .index-pair{gap:6mm}
 main .contents a{font-size:8.4pt;line-height:1.55}
 main .contents h2{font-size:12pt}
}
</style>"""
s=s.replace('<div class="site-nav-band">',styles+'<div class="site-nav-band">',1)
front,rest=s.split('<section class="mechanism">',1)
opening,rest=rest.split('<section class="full architecture"',1)
sections=re.split(r'(?=<section class="(?:full |start-page ))','<section class="full architecture"'+rest.split('</main>')[0])
pages={re.search(' id="([^"]+)"',block)[1]:block.strip() for block in sections if block.strip()}
pages['overview']='<section class="full experiments" id="overview"><h2>What differs between the paired engines?</h2>'+opening.split('</h2>',1)[1].replace('</section>','',1)+"""
<h3>From one score to a move</h3>
<p>A static evaluation asks who stands better on the board in front of the engine. A move changes the board and gives the opponent a turn. A good score immediately after a capture can disappear as soon as the opponent recaptures. Search tests those replies.</p>
"""+cols('<h3>Which moves get examined?</h3><p>'+passage('windows',4)+'</p><p>'+passage('windows',5)+'</p><p>'+passage('windows',7)+'</p>',
'<h3>How far does the engine look?</h3><p>'+passage('windows',8).split(' It averaged')[0]+'</p><p>Four plies is the training horizon. The search can reach much further. The released engines start each depth with full score bounds. Section 14 examines a separate experiment that used a prediction to narrow those bounds.</p>')+'</section>'
pages['forecast-checks']=pages['forecast-checks'].replace('The archived match in Section 14','The match in Section 14')
pages['design']=pages['design'].replace('It never added points to a move.', 'It never added points to a move.</p><p>'+passage('windows',2).replace('are rounded','were rounded'))
pages['mechanics']=page('mechanics','14.1 · What changed when the engine searched?',"""
<p>A window sets the range of scores a search tries to distinguish. Suppose the previous depth scored a position at +30 cp. A fixed ±40 cp window covers −10 to +70 cp. A deeper score of +80 cp forces a retry. A ±60 cp window reaches +90 cp, so that same score fits on the first pass.</p>
<h3>What happened on the clock?</h3><p>"""+passage('replay-effects',6)+"""</p><p>"""+passage('replay-effects',7)+"""</p>
<p>Both versions examined about 2.29 million nodes per move. The mean time difference was +0.54 ms (95% interval −0.96 to +2.02). We resampled 500 opening pairs 5,000 times, keeping the local and cloud cohorts separate. The measured saving in retries did not yield a clear saving in time.</p>
<h3>What changed when the budget was fixed?</h3>
<p>We also tested 500 paired boards with an empty cache. At depths five and six, retries per position actually rose from 0.236 to 0.272 and from 0.320 to 0.368. The benefit depended on the search budget.</p>
<p>At 16,000 nodes, the two methods chose different moves on seven boards. Three choices improved, three worsened and one tied. One extra completed ply saved 100 cp in one position. A lost ply cost 662 cp in another. The average change in centipawn loss was +1.25 (95% interval −0.54 to +4.34).</p>
<p>Stockfish 19 judged the alternatives at 60,000 nodes. Its preferred move had zero loss. We capped the difference between the unrestricted score and each forced alternative at 1,000 cp. These board tests measure decisions under equal budgets, separately from the timed matches.</p>
<h3>Did training or the search window change more decisions?</h3>
"""+table(['Change on 500 boards','Neural scores changed','Blended scores changed','Median absolute change','Moves changed'],[
 ['Training, full bounds','495','489','14 cp','156'],
 ['Training, fixed ±40 cp','495','489','14 cp','150'],
 ['Window only, same weights','0','0','0 cp','7']],'tight')+"""
<p>Changing the training objective affected almost every neural score. With both windows fixed at ±40 cp, Stockfish judged 71 of the 150 changed moves better, 70 worse and nine tied. The change in mean loss was +0.24 cp (95% interval −4.84 to +5.45). Changing a decision does not establish that it improved.</p>
<h3>Which features drove the window?</h3><p>"""+passage('effects',9).replace('can therefore influence search','could influence the experimental search')+"""</p>
<p>On these boards the score swung by at least 40 cp between successive depths in 0.8%, 13.8% and 16.9% of transitions for the narrow, middle and wide groups. The predictor distinguished some unstable positions, but this was insufficient to show a playing advantage.</p>""")
pages['interpret']=page('interpret','2.1 · Reading a position through the evaluator',"""
<p>The 12 named features per side give players a way to inspect JEPAfish. Material, space, activity and king safety describe different aspects of a position. Each has its own target during training. The remaining 180 features per side can encode patterns without a prescribed meaning.</p>
<h3>What does the forecast mean?</h3>
<p>"""+passage('features',6)+"""</p>
<p>The future board supplies the target only during training. The network sees no list of the intervening moves. It must learn which properties of the current board tend to persist and which tend to change. A good prediction of the features need not give a good prediction of the score.</p>
<p>"""+passage('dashboard',2)+"""</p>
<h3>How much does one piece contribute?</h3>
<p>The Arena heatmap measures the change in score when the evaluator omits one piece’s inputs while holding the turn and game phase fixed. This probes the score locally. Removing an input does not represent a legal move, and the effects of different pieces can overlap.</p>
<h3>Why average the two scores?</h3>
<p>The blend responds immediately to exchanges through the classical rules. The network distinguishes positions with similar material. In an earlier test we removed the classical term from one player’s static score while keeping the same neural weights and search. The blend won 43 games, drew 31 and lost 26 at 8,000 nodes. Its 58.5% score corresponded to +60 match Elo with a 95% interval from −4 to +127.</p>
<p>The neural score alone fit the annotations better, yet the blend scored more points in that match. The interval includes a tie. The best mixing weight remains open.</p>
<h3>What do labels cost in play?</h3>
<p>With full search bounds, JEPAfish scored <a href="./?games=1136">50.5% against Latent JEPAfish</a>. That result leaves the effect on strength unresolved. Sections 5–9 examine a different question. When only 12 features fit on each side, how much accuracy does assigning a meaning to every one of them cost?</p>""")
# Put future work with the discussion, followed by the references.
games,road=pages['dashboard'].split('<h2 id="roadmap">')
pages['dashboard']=games+'</section>'
pages['discussion']=pages['discussion'].rsplit('</section>',1)[0]+'<h2 id="roadmap">'+road
order=[
 ('overview','Training and play'),('training-method','1 · Predicting future features'),('evaluation','2 · Scoring a position'),('interpret','2.1 · Interpreting the score'),
 ('models','3 · Three matched pairs'),('small','4 · Small networks'),('latent','5 · Latent models'),('labeled','6 · Labeled models'),('winners','7 · Winners across the grid'),('seeds','8 · Ten training seeds'),('crossover','8.1 · When prediction helps'),('probes','9 · Decoding chess concepts'),('forecast-checks','9.1 · Forecast accuracy'),
 ('training','10 · Training data and error'),('limits','11 · Compression limits'),('protocol','12 · Experimental design'),('arena','13 · Arena results'),('standings','13.1 · Main standings'),('opponents','13.2 · JEPAfish matchups'),('smallresults','13.3 · Minnow and Guppy matchups'),('design','14 · Search windows and variants'),('mechanics','14.1 · Retries, depth and decisions'),('dashboard','15 · Three upsets'),('best-games','15.1 · Best games'),('discussion','16 · Conclusions and future work'),('references','References and reproducibility')]
assert {k for k,_ in order}==set(pages)
links=[f'<p><a href="#{k}">{label}<b>{i}</b></a></p>' for i,(k,label) in enumerate(order,2)]
toc='<section class="contents"><h2>Contents</h2><div class="index-pair"><div>'+''.join(links[:13])+'</div><div>'+''.join(links[13:])+'</div></div></section>'
s=front+toc+'\n'+'\n'.join(pages[k] for k,_ in order)+'\n</main>'+rest.split('</main>',1)[1]

s=s.replace('href="#features"', 'href="#interpret"').replace('>Feature maps</a>', '>Reading the evaluator</a>')
if not guppy:
 s=s.replace('Final results','Draft · Guppy games pending').replace('Each entry has 1,800 games.', 'Each completed entry has 1,800 games. Guppy and its control are pending.').replace('The leaderboard shows those four additional ratings beside this field.', 'The two smaller pairs are rated separately.').replace('<a href="./guppy/games.pgn.gz">','<a>')
 s=s.replace('href="./','href="https://jepafish.com/').replace('href="https://jepafish.com/study384.css','href="./study384.css').replace('href="https://jepafish.com/contact.css','href="./contact.css').replace('href="https://jepafish.com/site-nav.css','href="./site-nav.css')
(out/'JEPAfish-Study.html').write_text(s)
