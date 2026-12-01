from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from copy import deepcopy
from lxml import etree as E
import hashlib, json

ROOT=Path('/Users/ahrornosirov/Documents/Codex/2026-10-27/we-x20')
REF=Path('/Users/ahrornosirov/Downloads/Computer_Vision_Project_Proposal_Template_2026_2027.docx')
OUT=ROOT/'outputs/Truck_PTI_Research_Proposal.docx'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS={'w':W}; q=lambda x:'{'+W+'}'+x
with ZipFile(REF) as z: parts={n:z.read(n) for n in z.namelist()}
assert hashlib.sha256(REF.read_bytes()).hexdigest()==(ROOT/'work/pti/reference.sha256').read_text()
root=E.fromstring(parts['word/document.xml']); body=root.find(q('body')); slots=list(body)

def prop(parent,name,value=None):
    e=parent.find(q(name))
    if e is None: e=E.SubElement(parent,q(name))
    if value is not None: e.set(q('val'),str(value))
    return e

def setp(p,text,style='Normal',size=22,bold=False,color='000000',after=None):
    pp=p.find(q('pPr'))
    if pp is None: pp=E.Element(q('pPr'));p.insert(0,pp)
    if style: prop(pp,'pStyle',style)
    for tag in ['shd','pBdr']:
        for e in pp.findall(q(tag)): pp.remove(e)
    if after is not None: prop(pp,'spacing').set(q('after'),str(after))
    for e in list(p):
        if e is not pp:p.remove(e)
    r=E.SubElement(p,q('r')); rp=E.SubElement(r,q('rPr'))
    prop(rp,'sz',size);prop(rp,'color',color)
    if bold:prop(rp,'b')
    for j,line in enumerate(text.split('\n')):
        if j:E.SubElement(r,q('br'))
        t=E.SubElement(r,q('t'));t.text=line;t.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
    return p

def para(i,text,**kw):return setp(slots[i],text,**kw)
def remove(i):body.remove(slots[i])
def table(i,rows):
    t=slots[i]; trs=t.findall(q('tr'))
    while len(trs)<len(rows):
        r=deepcopy(trs[-1]);t.append(r);trs.append(r)
    for r in trs[len(rows):]:t.remove(r)
    for ri,(r,values) in enumerate(zip(trs,rows)):
        trp=prop(r,'trPr')
        for h in trp.findall(q('trHeight')):trp.remove(h)
        prop(trp,'cantSplit')
        if ri==0:prop(trp,'tblHeader')
        for c,value in zip(r.findall(q('tc')),values):
            cp=prop(c,'tcPr'); prop(cp,'vAlign','center')
            shade=prop(cp,'shd');shade.set(q('fill'),'17324D' if ri==0 else ('F3F6F8' if ri%2==0 else 'FFFFFF'))
            margins=prop(cp,'tcMar')
            for edge,v in [('top',65),('bottom',65),('left',85),('right',85)]:
                e=prop(margins,edge);e.set(q('w'),str(v));e.set(q('type'),'dxa')
            ps=c.findall(q('p'));p=ps[0]
            for old in ps[1:]:c.remove(old)
            setp(p,value,size=22,bold=ri==0,color='FFFFFF' if ri==0 else '000000',after=0)
            pp=p.find(q('pPr')); sp=prop(pp,'spacing');sp.set(q('line'),'240');sp.set(q('lineRule'),'auto')
    tp=prop(t,'tblPr');borders=prop(tp,'tblBorders')
    for edge in ['top','left','bottom','right','insideH','insideV']:
        e=prop(borders,edge,'single');e.set(q('sz'),'4');e.set(q('color'),'D9D9D9')

para(0,'COMPUTER VISION RESEARCH PROPOSAL',style='Small',size=19,bold=True)
para(1,'Research project proposal',style='Title',size=50)
para(3,'Working title: Automated Review of Truck Pre Trip Inspection Photos')
para(4,'Team / group: IDs 230085, 221297, 230033; names and group identifier pending')
para(5,'Version and date: v0.1 / 27 October 2026')
para(8,'Primary category: G - Efficient, Robust & Generalisable Vision')
para(11,'We will automate the first review of a truck\'s submitted PTI photo set. The system will organize component evidence, find missing or unusable views, highlight supported visible defects and generate a fleet review queue. Its inputs are photos plus a vehicle-specific view checklist; outputs are an evidence matrix, localized findings and review reasons. Images are essential because the target is visible condition and coverage.\nThe initial system covers tires/wheels, exterior panels, lights/reflectors and mirrors/glass. Coverage checking applies across these groups; defect models cover only classes with adequate training data. Tire cuts/cracks, panel dents/scratches and broken lenses or mirrors are candidate defect families. Their final inclusion is decided by the week-2 data audit.')
para(14,'Fleet staff currently review submitted truck photos manually, as reported by the team. Reviewing every photo is repetitive, while poor lighting, missing views and uncertain model scores can conceal defects or create false alarms. Industrial anomaly methods and vehicle damage datasets provide starting points [1,2]; lighting and pose variation remain a relevant challenge [3,4]. The unresolved question for this project is whether image-quality evidence improves submission-level triage on real fleet photographs. No reduction in workload has yet been measured.\nThe prototype supports visual review. Pressure, brake function, mechanical tightness, internal faults and exact tread depth require other evidence. A photo set cannot establish full roadworthiness [5].')
para(15,'Research question: Does quality-aware routing improve referral recall for submissions containing visible defects at a matched review budget, versus the same component models with score-only routing, on held-out trucks?')
para(16,'Proposal in one sentence: We investigate reliable fleet photo review by combining component evidence, defect scores and image quality, then measuring reviewer workload and missed visible defects.',style='Normal',size=22)

table(22,[
['Paper / venue / year','What it establishes','Relevant limitation and our difference'],
['[1] PatchCore\nCVPR 2022','Normal patch-feature memory supports anomaly detection and localization.','Nearest anomaly baseline. We reuse it; the experiment concerns quality-aware routing of complete truck submissions.'],
['[2] CarDD\nIEEE T-ITS 2023','A car damage dataset with six classes and detection/segmentation baselines.','Passenger-car imagery does not validate truck PTI performance. We evaluate on fleet images and grouped truck splits.'],
['[3] PIAD\nCVPR 2025','Addresses anomaly detection with changing object pose and illumination.','Uses object reconstruction and reflectance. Our bounded 2D photo workflow tests selective review without requiring reconstruction.']
])
para(24,'Nearest method and remaining gap: PatchCore [1] is the normal-appearance baseline; a compact supervised detector handles named damage where labels exist. Neither their integration nor component-specific models are claimed as novel. We test whether quality-conditioned routing improves the recall/workload trade-off for fleet submissions.')
para(25,'Possible venue and fit (provisional): ICIP or ICPR applied visual inspection, if controlled results justify it. PIAD [3] and MVTec AD 2 [4] motivate robustness tests; publication is not a project requirement.')
para(28,'Hypothesis: At thresholds fixed on validation data, routing unclear component views to review or recapture will reduce missed visible defects relative to score-only routing at a matched manual-review budget.')
para(29,'Candidate contribution: A reproducible packet-level evaluation and quality-conditioned routing policy for multiple truck components. The contribution is conditional on evidence of a better recall/workload trade-off.')
para(32,'Pipeline: upload photo set and vehicle ID; classify required views; check blur, exposure, visibility and duplicates; localize components; score damage; aggregate evidence into a review report.\nReuse pretrained visual features, a small detector and PatchCore. Develop the fleet annotation schema, view-completeness logic, quality routing and dashboard. Compare score-only and quality-aware policies using identical visual predictions. A secondary ablation tests conservative lighting normalization. At test time, only submitted photos and the vehicle checklist are available. Labels and technician findings are used only for training and evaluation. Outputs are possible defect, recapture/review required, or no supported visible issue flagged; no automatic dispatch approval.')

table(38,[
['Resource','Selected starting point and access status'],
['Data','Truck/tire access and photo submissions confirmed by team. Broader fleet data consent and labels pending. Planning target: 200-300 photo sets from 20-30 trucks, subject to access. CarDD [2] is supplementary; licence access pending.'],
['Baseline','PatchCore repository verified (Apache-2.0); execution untested. Compact supervised damage detector to be selected in week 1. Public data/model terms checked before use; no benchmark score assumed to transfer.'],
['Compute and pilot','Team reports MacBook M3 Pro and RTX 5060 8 GB. CUDA/software compatibility, RAM and storage untested. Start with small batches and 256-512 px component crops; measure memory, speed and small-crack visibility in week 1.']
])
table(42,[
['Experiment','Planned comparison','Metric / evidence'],
['Main','Score-only vs quality-aware routing; identical predictions and checklist rules','Defect-referral recall versus fraction of photo sets needing detailed review'],
['Ablation','Remove quality routing; separately add/remove normalization','Missed defects, false alarms, recapture rate; per-component results'],
['Held-out / stress','Unseen trucks; real low light, dirt and blur; synthetic changes secondary','Recall, false-clear count, completeness errors and uncertainty'],
['Claim-specific','Manual review vs assisted report; balanced reviewer assignment','Active review time, missed findings and reviewer agreement']
])
para(44,'Split and leakage prevention: Split by truck (provisionally 60/20/20); keep all dates, crops and duplicates of a truck together. Group standalone removed parts by physical component. Freeze test data before tuning. Ground truth includes component boxes, defect regions where feasible, image usability and missing required views.')
para(45,'Repeatability and uncertainty: Referral recall is the fraction of defect-positive submissions routed to review or recapture; report localized detector recall separately. Use three stochastic training seeds, raw counts and 95% intervals clustered by truck. Distinct defect events determine evidence strength. Rare classes are exploratory; balanced reviewer sets limit memory effects.')
para(46,'Support / refutation criterion: Support requires higher defect-referral recall at a matched review budget. Lower assisted review time is a separate claim requiring timed evidence. A false-clear is a set containing a supported visible defect routed as routine. Count recapture as work. If gains vanish on held-out trucks or shift excessive work to drivers, the claim is unsupported.')

table(53,[
['Milestone','Target / lead','Evidence to produce'],
['Scope and access','Weeks 1-2 / M1','Data audit; fleet view checklist; pilot labels; frozen scope'],
['Reproduce','Weeks 3-4 / M2','Baseline outputs; grouped split; GPU memory and runtime'],
['Develop and test','Weeks 5-6 / M2, M3','Quality routing; coverage checks; working report interface'],
['Evaluate and analyse','Weeks 7-8 / all','Held-out comparison, ablations, reviewer study and failure analysis'],
['Report and release','Weeks 9-10 / all','Reproducible code, model cards, final report and demonstration']
])
table(55,[
['Student name / ID','Technical ownership','Evidence of contribution'],
['M1 - ID 230085','Data, annotation and evaluation','Dataset manifest, grouped splits, metrics and label audit'],
['M2 - ID 221297','Visual models and routing','Training code, ablations and runtime measurements'],
['M3 - ID 230033','Upload, evidence report and integration','Dashboard, API, audit log and workflow tests']
])
table(58,[
['Main risk','Early check / trigger','Fallback that preserves the question'],
['Too few real defects','Week 2: count distinct events in each family and split','Retain multi-component coverage; reduce defect classes and label conclusions exploratory.'],
['Poor transfer or excess alerts','Week 4: baseline on fleet validation sets','Use guided capture and fewer truck configurations; keep the same routing comparison.']
])
para(60,'Permissions and safeguards: Confirm fleet permission to use and retain PTI photos. Restrict access; redact unrelated personal data in exports. Technician review defines labels. Run in shadow mode with all decisions checked; the report does not certify roadworthiness. Keep model scores separate from calibrated probabilities.')
para(61,'Support or decision needed: Lecturer approval of category G and scope; team names; final deadline; fleet checklist and data-use terms. Ten weeks is a planning assumption. Team size and hardware are reported by the team; role assignments are proposed and training feasibility remains to be tested.')

refs=[
'[1] Karsten Roth, Latha Pemula, Joaquin Zepeda, Bernhard Schölkopf, Thomas Brox and Peter Gehler. Towards Total Recall in Industrial Anomaly Detection. CVPR main conference, 2022, pp. 14318-14328. https://arxiv.org/abs/2106.08265',
'[2] Xinkuang Wang, Wenjing Li and Zhongcheng Wu. CarDD: A New Dataset for Vision-Based Car Damage Detection. IEEE Transactions on Intelligent Transportation Systems, 24(7), 7202-7214, 2023. https://doi.org/10.1109/TITS.2023.3258480',
'[3] Kaichen Yang, Junjie Cao, Zeyu Bai, Zhixun Su and Andrea Tagliasacchi. PIAD: Pose and Illumination agnostic Anomaly Detection. CVPR main conference, 2025, pp. 4734-4743. https://kaichen-yang.github.io/piad/'
]
for i,t in zip([67,68,69],refs):para(i,t)
para(71,'[4] Lars Heckler-Kram, Jan-Hendrik Neudeck, Ulla Scheler, Rebecca König and Carsten Steger. The MVTec AD 2 Dataset: Advanced Scenarios for Unsupervised Anomaly Detection. International Journal of Computer Vision, 134, article 175, 2026. https://doi.org/10.1007/s11263-026-02743-0\n[5] Federal Motor Carrier Safety Administration. Motor Carrier Safety Planner, section 6.3.4, Equipment, Inspection, and Use (392.7-392.9). Accessed 27 October 2026. https://csa.fmcsa.dot.gov/SafetyPlanner/MyFiles/SubSections.aspx?ch=23&eta=41714&sec=68&sub=166')
para(73,'Fleet PTI photos: team-reported access; collection, broader-use consent and annotations pending.\nPatchCore code: https://github.com/amazon-science/patchcore-inspection - Apache-2.0; inspected, execution untested.\nCarDD data/code: https://cardd-ustc.github.io/ - licensing form required; access pending. Passenger-car data is supplementary.\nMVTec AD: https://www.mvtec.com/research-teaching/datasets/mvtec-ad - CC BY-NC-SA 4.0; optional pipeline smoke test, not truck validation.\nModel checkpoint: compact pretrained backbone/detector selected and version-pinned after the week-1 compatibility pilot.')
para(75,'Pending: member names, group identifier, confirmed deadline and lecturer approval.',style='Small',size=19)
para(76,'Pending: dataset permission record, actual class counts and completed hardware pilot.',style='Small',size=19)
para(77,'Included: one research question, related work, baselines, ablation, held-out evaluation and fallback.',style='Small',size=19)
para(83,'OpenAI Codex assisted with scoping, source discovery, drafting and document formatting. The team must verify the cited methods, access terms and proposed protocol before submission. No model has been trained or evaluated for this proposal.',style='Normal',size=22)

for i in [2,9,10,13,21,27,31,37,41,47,52,62,66,78,79,80,82]:remove(i)
# Preserve headings and template role structure while using black title text.
for i in [19,35,50,65]:
    text=''.join(slots[i].xpath('.//w:t/text()',namespaces=NS))
    setp(slots[i],text,style='Title',size=50)
for i in [7,12,20,26,30,36,40,51,57,70,72,74,81]:
    text=''.join(slots[i].xpath('.//w:t/text()',namespaces=NS))
    setp(slots[i],text,style='Heading2',size=23,bold=True)
# Remove residual page title borders, including those inherited directly by empty answer slots.
for p in root.xpath('//w:p',namespaces=NS):
    pp=p.find(q('pPr'))
    if pp is not None:
        for border in pp.findall(q('pBdr')): pp.remove(border)
        style=pp.find(q('pStyle'))
        if style is not None and style.get(q('val'))=='Title':
            borders=prop(pp,'pBdr')
            for edge in ['top','left','bottom','right','between','bar']:prop(borders,edge,'nil')
header=E.fromstring(parts['word/header1.xml'])
for t in header.xpath('//w:t',namespaces=NS):
    if t.text:t.text=t.text.replace('PROPOSAL TEMPLATE','RESEARCH PROPOSAL')
settings=E.fromstring(parts['word/settings.xml']);prop(settings,'updateFields','true')
def xml(x):return E.tostring(x,xml_declaration=True,encoding='UTF-8',standalone=True)
parts['word/document.xml']=xml(root);parts['word/header1.xml']=xml(header);parts['word/settings.xml']=xml(settings)
with ZipFile(OUT,'w',ZIP_DEFLATED) as z:
    for n,b in parts.items():z.writestr(n,b)
inventory=json.loads((ROOT/'work/pti/package_inventory.json').read_text())
with ZipFile(OUT) as z:
    for n,v in inventory.items():
        if v['policy']=='preserve':assert hashlib.sha256(z.read(n)).hexdigest()==v['sha256'],n
assert hashlib.sha256(REF.read_bytes()).hexdigest()==(ROOT/'work/pti/reference.sha256').read_text()
text=' '.join(root.xpath('//w:t/text()',namespaces=NS))
assert '[Name' not in text and '[Tools' not in text
print(OUT)
print('Words:',len(text.split()),'Preserve-only package check: passed')
