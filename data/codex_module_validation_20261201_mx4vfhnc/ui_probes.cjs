const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const code = fs.readFileSync("app/static/app.js", "utf8");
const records = {};
const nodes = new Map();
function el() {
  return {
    children: [], style: {}, value: "", disabled: false, listeners: {},
    appendChild(c) {this.children.push(c)}, replaceChildren(){this.children=[]},
    addEventListener(e, fn){this.listeners[e]=fn}, focus(){},
  };
}
const responses = [
  {ok:false, detail:"Temporary 503"},
  {ok:true, answer:"API recovered", sources:[{source:"policies/leave.md", title:"Holiday", citation:"[1]"}]},
];
const jobs = [
  {status:"queued"}, {status:"running", progress:{completed:1,total:3}}, {status:"succeeded", result:{documents:3,chunks:8}},
];
const progress = {};
let counter = 0;
const context = vm.createContext({
  document:{getElementById(id){if(!nodes.has(id))nodes.set(id,el());return nodes.get(id)},createElement:el},
  sessionStorage:{getItem(){return null},setItem(){},removeItem(){}},
  setTimeout(fn){if(nodes.has("ingestBtn")) progress[counter++]=nodes.get("ingestBtn").textContent;fn()},
  fetch:async function(url){
    if (url==="/api/health") return {ok:true,json:async()=>({status:"healthy"})};
    if (url==="/api/stats") return {ok:true,json:async()=>({indexed_chunks:10})};
    if (url==="/api/chat") { const c=responses.shift(); return {ok:c.ok,json:async()=>c}; }
    if (url==="/api/ingest") return {ok:true,json:async()=>({id:"fixture"})};
    if (url==="/api/jobs/fixture") return {ok:true,json:async()=>jobs.shift()};
    throw Error(url);
  }
});
function allText(node) { return [node.textContent || "",...node.children.flatMap(allText)]; }
(async()=>{
  vm.runInContext(code,context);
  await vm.runInContext('sendMessage("test failure")',context);
  const first=allText(nodes.get("messages")).some(t=>t.includes("Temporary 503"));
  const enabled=vm.runInContext('!el.input.disabled',context);
  await vm.runInContext('sendMessage("test retry")',context);
  const content=allText(nodes.get("messages"));
  const recovered=content.includes("API recovered");
  records["UI-02"]={status:first&&enabled&&recovered?"PASS":"FAIL",observed:`Hiện lỗi 503=${first}; input mở lại=${enabled}; trả lời sau retry=${recovered}.`,layer:"contract"};
  await vm.runInContext('ingest()',context);
  const final=allText(nodes.get("messages")).some(t=>t.includes("Đã index 3 tài liệu"));
  const sources=content.some(t=>t.includes("Holiday")||t.includes("policies/leave.md"));
  const seen=Object.values(progress).includes("1/3");
  records["UI-03"]={status:sources&&seen&&final?"PASS":"FAIL",observed:`Citation hiện nguồn=${sources}; tiến độ 1/3=${seen}; hiển thị hoàn tất=${final}.`,layer:"contract"};
  fs.writeFileSync(path.join(__dirname,"ui-probes.json"),JSON.stringify(records,null,2)+"\n");
})().catch(e=>{console.error(e);process.exitCode=1});

