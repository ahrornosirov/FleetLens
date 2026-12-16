const pptxgen = require('pptxgenjs');
// Theme colors are written by the pptx skill's apply_theme.js; point APPLY_THEME_JS at it, or the deck keeps default theme colors.
const applyTheme = process.env.APPLY_THEME_JS ? require(process.env.APPLY_THEME_JS).applyTheme : async () => {};

const FIG = require('path').join(__dirname, '../report/figures/');
const OUT = require('path').join(__dirname, '../../FleetLens_Presentation.pptx');

const THEME = {
  name: 'FleetLens',
  headFontFace: 'Calibri',
  bodyFontFace: 'Calibri',
  colors: {
    dk1: '14233C', lt1: 'FFFFFF', dk2: '4A5A70', lt2: 'EEF3F9',
    accent1: 'E8A317', accent2: '2C5D99', accent3: '2E7D4F', accent4: 'C0392B',
    accent5: '8FA6C4', accent6: '6B7B8F', hlink: '2C5D99', folHlink: '6B7B8F',
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = 'LAYOUT_16x9'; // 10 x 5.625
pres.title = 'FleetLens - automated PTI photo screening';
pres.author = 'Dream Team: Axror Nosirov, Jahongir Islomov, Abbos Obidxojayev';
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: 'DARK_TITLE',
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 1.5, w: 5.6, h: 1.4, fontSize: 40, bold: true, color: C.background1, valign: 'bottom', margin: 0 }, text: '' } },
    { placeholder: { options: { name: 'body', type: 'body', x: 0.6, y: 3.05, w: 5.4, h: 1.2, fontSize: 16, color: C.accent5, valign: 'top', margin: 0 }, text: '' } },
  ],
});
pres.defineSlideMaster({
  title: 'CONTENT',
  background: { color: C.background1 },
  slideNumber: { x: 9.3, y: 5.25, w: 0.4, h: 0.25, fontSize: 10, color: C.accent6 },
  objects: [
    { text: { text: 'FleetLens', options: { x: 0.5, y: 5.25, w: 2, h: 0.25, fontSize: 10, color: C.accent6, margin: 0 } } },
    { placeholder: { options: { name: 'title', type: 'title', x: 0.5, y: 0.3, w: 9, h: 0.7, fontSize: 28, bold: true, color: C.text1, valign: 'middle', margin: 0 }, text: '' } },
  ],
});

const notes = (s, t) => s.addNotes(t);
const card = (s, x, y, w, h, fill, name) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
  x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
const txt = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, margin: 0, fontSize: 14, color: C.text1, valign: 'top' }, o));
const circleNum = (s, x, y, n, fill, name) => {
  s.addShape(pres.shapes.OVAL, { x, y, w: 0.5, h: 0.5, fill: { color: fill }, line: { color: fill }, objectName: name });
  txt(s, String(n), { x, y, w: 0.5, h: 0.5, fontSize: 18, bold: true, color: C.background1, align: 'center', valign: 'middle', objectName: name + ' label' });
};
const img = (s, file, x, y, w, h, name, extra) => s.addImage(Object.assign({ path: FIG + file, x, y, w, h, altText: name, objectName: name }, extra || {}));

// 1 Title
pres.addSection({ title: 'Introduction' });
let s = pres.addSlide({ masterName: 'DARK_TITLE', sectionTitle: 'Introduction' });
s.addText('FleetLens', { placeholder: 'title' });
s.addText('Automated photo screening for truck pre-trip inspections. The driver uploads photos and FleetLens handles the analysis.', { placeholder: 'body' });
img(s, 'pti105_result.jpg', 6.2, 0.35, 3.45, 4.6, 'Damaged tire flagged by FleetLens');
txt(s, [{ text: 'Dream Team', options: { bold: true, color: C.background1, breakLine: true } }, { text: 'Axror Nosirov (230085) · Jahongir Islomov (230033) · Abbos Obidxojayev (221297)', options: { color: C.background1 } }], { x: 0.6, y: 4.45, w: 5.4, h: 0.6, fontSize: 11, objectName: 'Team' });
txt(s, 'Real field photo · cracked tread flagged automatically', { x: 6.2, y: 5.05, w: 3.45, h: 0.3, fontSize: 10, color: C.accent5 });
notes(s, 'FleetLens takes the photos a driver already captures during a pre-trip inspection and screens them automatically. The image is one of the real field photos from our test. The cracked, peeling tread was flagged with no human input.');

// 2 Problem / goal
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Introduction' });
s.addText('The driver does three things, FleetLens does the rest', { placeholder: 'title' });
const steps = [['Enter truck ID', 'One text field, no menus'], ['Upload all photos', 'Every photo from the walkaround'], ['Submit', 'Analysis starts automatically']];
steps.forEach(([h, d], i) => {
  const x = 0.5 + i * 3.05;
  card(s, x, 1.3, 2.85, 1.55, C.background2, 'Driver step ' + (i + 1));
  circleNum(s, x + 0.2, 1.45, i + 1, C.accent2, 'Step number ' + (i + 1));
  txt(s, h, { x: x + 0.85, y: 1.5, w: 1.9, h: 0.45, fontSize: 18, bold: true, valign: 'middle' });
  txt(s, d, { x: x + 0.2, y: 2.15, w: 2.5, h: 0.55, fontSize: 14, color: C.text2 });
});
card(s, 0.5, 3.15, 8.95, 1.8, C.text1, 'FleetLens automatic tasks');
txt(s, 'FleetLens then, automatically', { x: 0.75, y: 3.3, w: 8.4, h: 0.35, fontSize: 16, bold: true, color: C.accent1 });
txt(s, [
  { text: 'Recognises the truck part in every photo', options: { bullet: true, breakLine: true } },
  { text: 'Screens tires and body panels for damage and marks the location', options: { bullet: true, breakLine: true } },
  { text: 'Describes each photo in plain language and flags poor photos', options: { bullet: true, breakLine: true } },
  { text: 'Sends one report to the fleet team and a receipt to the driver', options: { bullet: true } },
], { x: 0.75, y: 3.7, w: 8.4, h: 1.15, fontSize: 14, color: C.background1, paraSpaceAfter: 3 });
notes(s, 'Earlier versions asked the driver to choose components and press analysis buttons. That was too much. Now the driver only enters the truck ID and uploads photos, and every analysis step runs automatically.');

// 3 Driver dashboard
pres.addSection({ title: 'What we built' });
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'What we built' });
s.addText('Driver dashboard: upload, then a live receipt', { placeholder: 'title' });
img(s, 'driver_upload.png', 0.5, 1.2, 3.86, 3.6, 'Driver upload screen');
img(s, 'driver_receipt.png', 4.6, 1.2, 2.2, 3.6, 'Driver receipt screen');
txt(s, 'The receipt shows', { x: 7.05, y: 1.2, w: 2.45, h: 0.35, fontSize: 16, bold: true });
txt(s, [
  { text: 'Progress while photos are analysed', options: { bullet: true, breakLine: true } },
  { text: 'Alerts for each photo', options: { bullet: true, breakLine: true } },
  { text: 'AI description of each photo', options: { bullet: true, breakLine: true } },
  { text: 'Retake requests from the fleet team', options: { bullet: true } },
], { x: 7.05, y: 1.6, w: 2.45, h: 2.6, fontSize: 14, color: C.text2, paraSpaceAfter: 6 });
notes(s, 'Left: the whole driver form. Right: the receipt for our 22-photo test. It shows 22 photos checked, 7 with alerts, and an AI description under every photo.');

// 4 Fleet dashboard
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'What we built' });
s.addText('Fleet dashboard: every concern in one report', { placeholder: 'title' });
img(s, 'fleet_review.png', 0.5, 1.15, 5.73, 4.0, 'Fleet review dashboard');
const fleetPts = [['Inspection queue', 'Each driver submission appears automatically'], ['Maintenance report', 'Lists flagged photos, each with a link to the photo'], ['Boxes on photos', 'Highlighted tire and panel areas to verify'], ['Reviewer controls', 'Record findings, request a retake, export']];
fleetPts.forEach(([h, d], i) => {
  const y = 1.15 + i * 1.0;
  card(s, 6.5, y, 3.0, 0.85, C.background2, 'Fleet feature ' + (i + 1));
  txt(s, h, { x: 6.65, y: y + 0.08, w: 2.75, h: 0.3, fontSize: 14, bold: true });
  txt(s, d, { x: 6.65, y: y + 0.4, w: 2.75, h: 0.42, fontSize: 11, color: C.text2 });
});
notes(s, 'The fleet manager sees the test inspection with 7 photos that have model cues. Each is linked so the reviewer can open it, confirm or reject the alert, and request a retake if needed.');

// 5 Pipeline
pres.addSection({ title: 'How it works' });
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'How it works' });
s.addText('How each photo is analysed', { placeholder: 'title' });
const flow = [['Upload', 'Truck ID + photos'], ['Quality check', 'Brightness, size, detail'], ['CLIP router', 'Which truck part?']];
flow.forEach(([h, d], i) => {
  const x = 0.5 + i * 1.95;
  card(s, x, 1.55, 1.65, 1.05, C.background2, 'Pipeline step ' + h);
  txt(s, h, { x: x + 0.1, y: 1.65, w: 1.45, h: 0.35, fontSize: 14, bold: true, align: 'center' });
  txt(s, d, { x: x + 0.1, y: 2.0, w: 1.45, h: 0.5, fontSize: 11, color: C.text2, align: 'center' });
  if (i < 2) s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 1.68, y: 1.95, w: 0.25, h: 0.25, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: 'Arrow ' + i });
});
s.addShape(pres.shapes.RIGHT_ARROW, { x: 6.0, y: 1.95, w: 0.35, h: 0.25, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: 'Arrow to detectors' });
const det = [['Tire detector', 'YOLO11n + condition classifier', C.accent2], ['Body detector', 'YOLO11n at 4 scales', C.accent2], ['Other or unclear', 'Manual fleet review', C.accent6]];
det.forEach(([h, d, col], i) => {
  const y = 1.05 + i * 0.75;
  card(s, 6.45, y, 3.05, 0.62, col, 'Branch ' + h);
  txt(s, h, { x: 6.6, y: y + 0.06, w: 2.85, h: 0.26, fontSize: 13, bold: true, color: C.background1 });
  txt(s, d, { x: 6.6, y: y + 0.32, w: 2.85, h: 0.26, fontSize: 11, color: C.background1 });
});
card(s, 0.5, 3.4, 5.5, 1.55, C.accent1, 'AI inspector');
txt(s, 'AI inspector · Qwen2.5-VL 3B (local)', { x: 0.7, y: 3.5, w: 5.1, h: 0.35, fontSize: 15, bold: true });
txt(s, 'Describes every photo, notes visible defects and photo quality, and labels photos the router could not place. Runs on the laptop in about 3 s per photo.', { x: 0.7, y: 3.9, w: 5.1, h: 0.95, fontSize: 13 });
card(s, 6.45, 3.4, 3.05, 1.55, C.text1, 'Report');
txt(s, 'Report', { x: 6.6, y: 3.5, w: 2.8, h: 0.35, fontSize: 15, bold: true, color: C.accent1 });
txt(s, 'Fleet dashboard and driver receipt, updated live', { x: 6.6, y: 3.9, w: 2.8, h: 0.9, fontSize: 13, color: C.background1 });
notes(s, 'Every photo goes through a quick quality check, then a CLIP model decides which truck part it shows. Tires go to the tire detector, panels to the scratch and dent detector, and anything else goes to manual review. The AI inspector then adds a description and can rescue photos the router was unsure about.');

// 6 Models table
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'How it works' });
s.addText('The models behind each step', { placeholder: 'title' });
const hdr = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text1 } } });
const rows = [
  [hdr('Step'), hdr('Model'), hdr('Role')],
  ['Router', 'CLIP ViT-B/32, quantized ONNX', 'Recognizes the truck part; abstains when unsure'],
  ['Tire check', 'YOLO11n wheel detector + condition classifier (v2)', 'Finds each tire and flags possible damage at a score of 0.50 or higher'],
  ['Body check', 'YOLO11n, 12 epochs, 384–768 px scales', 'Boxes possible scratches and dents'],
  ['AI inspector', 'Qwen2.5-VL 3B via Ollama', 'Description, defect notes, photo quality, part'],
  ['Queue and app', 'Flask + SQLite worker', 'One photo at a time, survives restarts'],
];
s.addTable(rows, { x: 0.5, y: 1.2, w: 9.0, colW: [1.6, 3.5, 3.9], fontSize: 13, color: C.text1, border: { type: 'solid', pt: 0.75, color: HEX.accent5 }, fill: { color: C.background1 }, valign: 'middle', rowH: 0.55 });
notes(s, 'All models run locally. The detectors were trained in this project: tire classifier v2 on 363 commercial and 1,323 TyreNet images, body detector on public scratch and dent data. On public data the body detector reached 54% scratch AP50 but only 21.5% dent AP50.');

// 7 Safety rules
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'How it works' });
s.addText('Safety rules built into the logic', { placeholder: 'title' });
const rules = [
  ['AI can raise a concern, never clear one', 'The language model cannot cancel a detector alert. On tires and panels, only the trained detectors create alerts.'],
  ['The reviewer always wins', 'If a fleet reviewer edits a photo while a model is running, the model result is discarded.'],
  ['Abstain rather than guess', 'If the router is unsure, the photo goes to manual review, not through the wrong detector.'],
  ['No automatic pass', 'FleetLens never marks a truck fit for service. A person makes the final decision.'],
];
rules.forEach(([h, d], i) => {
  const x = 0.5 + (i % 2) * 4.6, y = 1.2 + Math.floor(i / 2) * 1.95;
  card(s, x, y, 4.4, 1.75, C.background2, 'Rule ' + (i + 1));
  circleNum(s, x + 0.2, y + 0.2, i + 1, C.accent1, 'Rule number ' + (i + 1));
  txt(s, h, { x: x + 0.85, y: y + 0.22, w: 3.4, h: 0.5, fontSize: 15, bold: true, valign: 'middle' });
  txt(s, d, { x: x + 0.2, y: y + 0.85, w: 4.0, h: 0.8, fontSize: 13, color: C.text2 });
});
notes(s, 'These rules exist because the models are imperfect. In testing, the small language model reported wear on brand-new tires, so it is not allowed to create tire or panel alerts by itself.');

// 8 Test results
pres.addSection({ title: 'Results' });
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Results' });
s.addText('Real-photo test: 22 field photos, end to end', { placeholder: 'title' });
const stats = [['22', 'photos submitted through the driver page'], ['22/22', 'photos received an AI description'], ['3/3', 'clearly damaged tires flagged'], ['< 4 min', 'to process the whole batch']];
stats.forEach(([n, l], i) => {
  const y = 1.15 + i * 1.0;
  txt(s, n, { x: 0.5, y, w: 1.9, h: 0.6, fontSize: 32, bold: true, color: C.accent2, valign: 'middle' });
  txt(s, l, { x: 2.45, y: y + 0.08, w: 2.3, h: 0.6, fontSize: 13, color: C.text2, valign: 'middle' });
});
s.addChart(pres.charts.BAR, [{ name: 'Photos', labels: ['Real damage', 'Needs a look', 'Likely false alarm', 'Missed issue'], values: [4, 2, 1, 1] }], {
  x: 5.0, y: 1.1, w: 4.5, h: 3.9, barDir: 'bar', showTitle: true, title: 'What the 7 alerts and 1 miss were', titleFontSize: 13, titleColor: HEX.dk1, titleFontFace: '+mn-lt',
  chartColors: [HEX.accent3, HEX.accent1, HEX.accent4, HEX.accent6], showValue: true, dataLabelPosition: 'outEnd', dataLabelFontSize: 12, dataLabelColor: HEX.dk1, dataLabelFontFace: '+mn-lt',
  catAxisLabelColor: HEX.dk2, catAxisLabelFontSize: 12, catAxisLabelFontFace: '+mn-lt', valAxisHidden: true, valGridLine: { style: 'none' }, catGridLine: { style: 'none' }, showLegend: false, catAxisOrientation: 'maxMin', barGapWidthPct: 60,
});
notes(s, '22 photos covering tractors, trailers, tires, night shots, undercarriage and air hoses were sampled from the 133-photo field set and submitted like a real driver. Seven alerts: four clearly real (tires 105, 107, 113 and panel scuffs on 93), two that need a person to look (36 and 82) and one likely false alarm (26). One worn tire (100) was missed. These judgements were made by eye, not by a technician.');

// 9 Examples
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Results' });
s.addText('What the detectors found on real photos', { placeholder: 'title' });
const ex = [['pti105_result.jpg', 'Cracked, peeling tread'], ['pti107_result.jpg', 'Chunked tread'], ['pti113_result.jpg', 'Surface cracking']];
ex.forEach(([f, c], i) => {
  const x = 0.5 + i * 1.95;
  img(s, f, x, 1.15, 1.8, 2.4, 'Tire result ' + c);
  txt(s, c, { x, y: 3.6, w: 1.8, h: 0.3, fontSize: 12, color: C.text2 });
});
img(s, 'pti93_result.jpg', 6.4, 1.15, 3.1, 2.325, 'Panel scuff result');
txt(s, 'Scuff marks on trailer panel, at night', { x: 6.4, y: 3.6, w: 3.1, h: 0.3, fontSize: 12, color: C.text2 });
card(s, 0.5, 4.1, 9.0, 0.95, C.background2, 'Example caption');
txt(s, 'Yellow boxes: tires scored as possible damage (score shown). Red box: possible scratch. Every box is a cue for the fleet team to check.', { x: 0.7, y: 4.2, w: 8.6, h: 0.75, fontSize: 14, valign: 'middle' });
notes(s, 'These are the system’s actual outputs on the field photos, with scores. The tire boxes overlap because the detector scores each tire it finds in a pair of dual wheels.');

// 10 Fixes
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Results' });
s.addText('What the test taught us, and what we fixed', { placeholder: 'title' });
const fixes = [
  ['AI flagged wear on healthy tires (photos 41 and 53)', 'On tires and panels, AI notes are now informational only; trained detectors decide'],
  ['Truck front and air hose photos were left "unclear"', "The AI's part label is used: they are now labeled and sent for manual review"],
  ['3 photos got no AI notes when memory was low', 'The memory guard waits and retries: 0 failures on the retest'],
];
txt(s, 'Before', { x: 0.5, y: 1.15, w: 4.2, h: 0.35, fontSize: 16, bold: true, color: C.accent4 });
txt(s, 'After the fix', { x: 5.3, y: 1.15, w: 4.2, h: 0.35, fontSize: 16, bold: true, color: C.accent3 });
fixes.forEach(([b, a], i) => {
  const y = 1.6 + i * 1.15;
  card(s, 0.5, y, 4.2, 0.95, C.background2, 'Before ' + (i + 1));
  txt(s, b, { x: 0.7, y: y + 0.1, w: 3.8, h: 0.75, fontSize: 13, valign: 'middle' });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 4.85, y: y + 0.33, w: 0.3, h: 0.3, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: 'Fix arrow ' + (i + 1) });
  card(s, 5.3, y, 4.2, 0.95, C.text1, 'After ' + (i + 1));
  txt(s, a, { x: 5.5, y: y + 0.1, w: 3.8, h: 0.75, fontSize: 13, color: C.background1, valign: 'middle' });
});
notes(s, 'We first tried the 7B vision model. It crashed the Mac: its weights are 5.6 GB, and with the disk 99% full macOS could not swap. The 3B model uses about 3.3 GB and runs in about 3 seconds per photo.');

// 11 Limits & next
pres.addSection({ title: 'Next steps' });
s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Next steps' });
s.addText('Honest limits and what comes next', { placeholder: 'title' });
card(s, 0.5, 1.15, 4.4, 3.85, C.background2, 'Limitations');
txt(s, 'Limitations', { x: 0.7, y: 1.3, w: 4, h: 0.35, fontSize: 16, bold: true, color: C.accent4 });
txt(s, [
  { text: '3B language model is weak at judging damage', options: { bullet: true, breakLine: true } },
  { text: 'Dent recall is low; gradual tire wear can be missed', options: { bullet: true, breakLine: true } },
  { text: 'Lights, air lines and undercarriage go to manual review', options: { bullet: true, breakLine: true } },
  { text: 'Blur check missed one hazy photo', options: { bullet: true, breakLine: true } },
  { text: 'No technician-confirmed labels yet', options: { bullet: true } },
], { x: 0.7, y: 1.75, w: 4.0, h: 3.1, fontSize: 14, color: C.text1, paraSpaceAfter: 6 });
card(s, 5.1, 1.15, 4.4, 3.85, C.text1, 'Next steps');
txt(s, 'Next steps', { x: 5.3, y: 1.3, w: 4, h: 0.35, fontSize: 16, bold: true, color: C.accent1 });
txt(s, [
  { text: 'Label the 133 field photos with technicians', options: { bullet: true, breakLine: true } },
  { text: 'Retrain on truck dents and tread wear', options: { bullet: true, breakLine: true } },
  { text: 'Add a sharpness check and an undercarriage category', options: { bullet: true, breakLine: true } },
  { text: 'Move to a GPU server for a larger vision model', options: { bullet: true, breakLine: true } },
  { text: 'Email and SMS notifications', options: { bullet: true } },
], { x: 5.3, y: 1.75, w: 4.0, h: 3.1, fontSize: 14, color: C.background1, paraSpaceAfter: 6 });
notes(s, 'FleetLens is a triage tool: it puts the right photos in front of the fleet team quickly. It is not a replacement for a physical inspection.');

// 12 Close
s = pres.addSlide({ masterName: 'DARK_TITLE', sectionTitle: 'Next steps' });
s.addText('Live demo', { placeholder: 'title' });
s.addText('Driver: 127.0.0.1:5065/driver\nFleet team: 127.0.0.1:5065/review\nStart: Start Smart FleetLens.command', { placeholder: 'body' });
img(s, 'driver_upload.png', 6.3, 0.9, 3.2, 2.98, 'Driver upload screen');
notes(s, 'For the demo, double-click the launcher, submit a few photos as a driver, then switch to the fleet dashboard and watch the results arrive.');

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log('wrote', OUT);
})();
