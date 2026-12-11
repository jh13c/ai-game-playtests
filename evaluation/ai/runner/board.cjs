const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");
const readline = require("node:readline");
const {performance} = require("node:perf_hooks");
const {chromium} = require("playwright");
const sharp = require("sharp");

const [packetDir, evidenceDir] = process.argv.slice(2);
const localChrome = process.env.PLAYTEST_CHROME;
const viewport = {width: 900, height: 940};
let browser, context, page, server, firstInput, frameNumber = 0;
fs.mkdirSync(path.join(evidenceDir, "frames"), {recursive: true});
const record = (event) => fs.appendFileSync(path.join(evidenceDir, "browser.jsonl"), JSON.stringify({utc: new Date().toISOString(), ...event}) + "\n");
const elapsed = () => firstInput === undefined ? null : (performance.now() - firstInput) / 1000;

async function openPage() {
  if (page) return;
  server = http.createServer((req, res) => {
    if (req.url !== "/PLAY.html" || req.method !== "GET") { res.writeHead(404).end(); return; }
    res.writeHead(200, {"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"});
    fs.createReadStream(path.join(packetDir,"PLAY.html")).pipe(res);
  });
  await new Promise((resolve,reject) => {server.once("error",reject); server.listen(0, "127.0.0.1", resolve);});
  const url = "http://127.0.0.1:" + server.address().port + "/PLAY.html";
  browser = await chromium.launch({...(localChrome ? {executablePath:localChrome} : {channel:"chrome"}), headless:true, chromiumSandbox:true});
  context = await browser.newContext({viewport, locale:"en-US", timezoneId:"America/Los_Angeles", reducedMotion:"no-preference", deviceScaleFactor:1, acceptDownloads:false, serviceWorkers:"block"});
  await context.route("**/*", route => {
    const address = route.request().url();
    return address === url || address.startsWith("data:") || address.startsWith("blob:") ? route.continue() : route.abort();
  });
  page = await context.newPage();
  await page.goto(url, {waitUntil:"load", timeout:35000});
  await page.waitForTimeout(350);
  record({kind:"open", browser:browser.version(), viewport, locale:"en-US",reduced_motion:"no-preference"});
}
const definitions = [
  ["screen", "Open your assigned board or look at its current screenshot. Coordinates are CSS pixels from its top left. Observing alone does not start the timer.", {}],
  ["click", "Click one point with the mouse and see the result. For a single two-click gesture (such as selecting a source and destination), supply both points.", {x:"integer",y:"integer",x2:"integer?",y2:"integer?"}],
  ["drag", "Drag from one point to another and see the result.", {x:"integer",y:"integer",x2:"integer",y2:"integer"}],
  ["key", "Press one ordinary game key, such as ArrowUp, ArrowLeft, ArrowDown, ArrowRight, Enter, Escape, Space or a letter. Returns the resulting screenshot.", {key:"string"}],
  ["scroll", "Scroll vertically by the signed number of pixels. Use this to read visible page instructions below the board.", {dy:"integer"}],
];
const toolList = definitions.map(([name,description,fields]) => ({name,description,annotations:{readOnlyHint:name==="screen",destructiveHint:false,openWorldHint:false},inputSchema:{type:"object",properties:Object.fromEntries(Object.entries(fields).map(([k,t])=>[k,{type:t.replace("?","")}])),required:Object.entries(fields).filter(([,t])=>!t.endsWith("?")).map(([k])=>k),additionalProperties:false}}));
function point(x,y) {
  if(!Number.isInteger(x)||!Number.isInteger(y)||x<0||x>=viewport.width||y<0||y>=viewport.height) throw Error("Point must be inside the screenshot.");
}
async function observeInput() {
  const start=performance.now();
  const shots=[];
  const offsets=[];
  for(const offset of [60,280]){
    await page.waitForTimeout(Math.max(0,offset-(performance.now()-start)));
    const t=performance.now();
    const png=await page.screenshot({type:"png",timeout:15000});
    offsets.push(Math.round((t+performance.now())/2-start));
    shots.push(png);
  }
  await page.waitForTimeout(Math.max(0,650-(performance.now()-start)));
  return {shots,offsets};
}
async function interact(name,a) {
  await openPage();
  const before = elapsed();
  let outcome = "observed";
  const inputTimes = [];
  const input = async fn => {
    if (firstInput === undefined) firstInput = performance.now();
    if (elapsed() >= 240) { outcome = "time_limit"; return; }
    inputTimes.push({utc:new Date().toISOString(), seconds:Number(elapsed().toFixed(3))});
    await fn(); outcome = "sent";
  };
  if (name !== "screen" && before !== null && before >= 240) outcome = "time_limit";
  else if (name === "click") {
    point(a.x,a.y);
    const pair = a.x2 !== undefined || a.y2 !== undefined;
    if(pair) point(a.x2,a.y2);
    await input(()=>page.mouse.click(a.x,a.y));
    if(pair) { await page.waitForTimeout(150); await input(()=>page.mouse.click(a.x2,a.y2)); }
  } else if (name === "drag") {
    point(a.x,a.y); point(a.x2,a.y2);
    await input(async()=>{await page.mouse.move(a.x,a.y); await page.mouse.down(); await page.mouse.move(a.x2,a.y2,{steps:7}); await page.mouse.up();});
  } else if (name === "key") {
    if(!/^(Arrow(Up|Down|Left|Right)|Enter|Escape|Space|Tab|Backspace|[A-Za-z0-9])$/.test(a.key)) throw Error("Use an ordinary game key.");
    await input(()=>page.keyboard.press(a.key));
  } else if (name === "scroll") {
    if(!Number.isInteger(a.dy) || Math.abs(a.dy)>4000) throw Error("Scroll up or down by up to 4000 pixels.");
    await input(()=>page.mouse.wheel(0,a.dy));
  } else if (name !== "screen") throw Error("Unknown action");
  const observation=outcome==="sent" ? await observeInput() : null;
  const frame = "frames/" + String(++frameNumber).padStart(3,"0") + ".png";
  const image = await page.screenshot({path:path.join(evidenceDir,frame),type:"png",timeout:15000});
  const t = elapsed();
  const clock = t === null ? "Timer starts with the first click, key, drag, or scroll." : (t>=240 ? "Four-minute limit reached. Stop playing and rate your round." : "Round clock: " + t.toFixed(1) + " of 240 seconds.");
  const message = (outcome==="time_limit" ? "Input blocked at the time limit. " : "") + clock + " Screenshot " + frameNumber + ", 900 × 940.";
  const content=[];
  let early=null;
  if(observation){
    const panels=await Promise.all(observation.shots.map(shot=>sharp(shot).resize(450,470).png().toBuffer()));
    const strip=await sharp({create:{width:900,height:470,channels:3,background:"#ffffff"}}).composite(panels.map((input,i)=>({input,left:i*450,top:0}))).jpeg({quality:86}).toBuffer();
    const file=frame.replace(".png","-early.jpg");
    fs.writeFileSync(path.join(evidenceDir,file),strip);
    early={file,offsets_ms:observation.offsets};
    const caption="Early views for screenshot "+frameNumber+", left to right at about "+observation.offsets.join(" and ")+" ms after the input. Use the following full-size view for coordinates.";
    content.push({type:"text",text:caption},{type:"image",data:strip.toString("base64"),mimeType:"image/jpeg"});
  }
  content.push({type:"text",text:message},{type:"image",data:image.toString("base64"),mimeType:"image/png"});
  record({kind:"screen",action:name,args:a,outcome,inputs:inputTimes,elapsed:t,frame,message,early});
  return {content};
}
async function handle(req) {
  if(req.id===undefined) return;
  let result;
  if(req.method==="initialize") result={protocolVersion:req.params.protocolVersion,capabilities:{tools:{}},serverInfo:{name:"game_board",version:"1.1.0"},instructions:"Use these screenshot, mouse, and keyboard tools to operate the single assigned game in Google Chrome. Make each play decision yourself from the visible page. Each input returns two early thumbnail views followed by the full-size current screen. Use the full-size screen for coordinates. A four-minute clock begins at your first game or scroll input."};
  else if(req.method==="tools/list") result={tools:toolList};
  else if(req.method==="tools/call") {
    try { result=await interact(req.params.name,req.params.arguments||{}); }
    catch(e) { const message=String(e.message); record({kind:"error",action:req.params.name,message}); result={isError:true,content:[{type:"text",text:message}]}; }
  } else if(req.method==="resources/list") result={resources:[]};
  else if(req.method==="resources/templates/list") result={resourceTemplates:[]};
  else if(req.method==="prompts/list") result={prompts:[]};
  else if(req.method==="ping") result={};
  else {process.stdout.write(JSON.stringify({jsonrpc:"2.0",id:req.id,error:{code:-32601,message:"Method not found"}})+"\n");return;}
  process.stdout.write(JSON.stringify({jsonrpc:"2.0",id:req.id,result})+"\n");
}
let pending=Promise.resolve();
const lines=readline.createInterface({input:process.stdin});
lines.on("line",line=>{if(line.trim()) pending=pending.then(()=>handle(JSON.parse(line))).catch(e=>process.stderr.write(String(e)+"\n"));});
async function close(){try{if(browser)await browser.close();}finally{if(server)server.close();}}
lines.on("close",()=>pending.finally(close));
process.on("SIGTERM",()=>close().finally(()=>process.exit(0)));
