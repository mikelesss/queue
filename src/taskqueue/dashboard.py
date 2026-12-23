# ruff: noqa: E501
import json

from src.taskqueue.models import Task

PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Очередь задач</title>
<style>
:root{--bg:#0f172a;--panel:#1e293b;--card:#273449;--text:#e2e8f0;--muted:#94a3b8}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--text)}
header{padding:20px 32px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
h1{margin:0;font-size:24px}
.stats{display:flex;gap:12px;padding:0 32px;flex-wrap:wrap}
.stat{background:var(--panel);border-radius:12px;padding:12px 18px;min-width:120px;border-top:4px solid var(--c)}
.stat b{display:block;font-size:26px}
.stat span{color:var(--muted);font-size:13px}
form{display:flex;gap:8px;padding:20px 32px;flex-wrap:wrap}
input,select,button{font:inherit;border-radius:8px;border:0;padding:9px 12px}
input{flex:1;min-width:220px;background:var(--panel);color:var(--text)}
select{background:var(--panel);color:var(--text)}
button{background:#6366f1;color:#fff;cursor:pointer}
button.ghost{background:var(--panel)}
button:hover{filter:brightness(1.15)}
.board{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px;padding:0 32px 32px}
.col{background:var(--panel);border-radius:14px;padding:12px;min-height:200px}
.col h2{font-size:15px;margin:4px 4px 12px;color:var(--muted)}
.card{background:var(--card);border-radius:10px;padding:10px 12px;margin-bottom:10px;border-left:5px solid var(--p)}
.meta{font-size:12px;color:var(--muted);margin-top:6px}
.actions{margin-top:8px;display:flex;gap:6px;flex-wrap:wrap}
.actions button{padding:5px 10px;font-size:13px}
#toast{position:fixed;bottom:20px;right:20px;background:#ef4444;color:#fff;padding:10px 16px;border-radius:10px;display:none}
</style></head>
<body>
<header>
<h1>Очередь задач</h1>
<div>
<button class="ghost" id="next">Взять следующую</button>
<button id="demo">Запустить демо</button>
<button class="ghost" id="clear">Очистить всё</button>
</div>
</header>
<div class="stats" id="stats"></div>
<form id="form">
<input id="payload" placeholder="Что нужно сделать?" required>
<select id="priority">
<option value="1">Приоритет 1 (срочно)</option>
<option value="2">Приоритет 2</option>
<option value="3" selected>Приоритет 3</option>
<option value="4">Приоритет 4</option>
<option value="5">Приоритет 5 (не срочно)</option>
</select>
<button type="submit">Добавить</button>
</form>
<div class="board" id="board"></div>
<div id="toast"></div>
<script>
const COLS=[["pending","Ожидают","#f59e0b"],["running","В работе","#38bdf8"],["done","Готово","#22c55e"],["dead","DLQ","#ef4444"]];
const PRIO=["","#ef4444","#f97316","#eab308","#3b82f6","#64748b"];
let state=__INITIAL__;
let demo=false;
const $=id=>document.getElementById(id);

function toast(msg){
  const t=$("toast");t.textContent=msg;t.style.display="block";
  setTimeout(()=>{t.style.display="none"},3000);
}

async function api(method,url,body){
  const r=await fetch(url,{method,headers:{"Content-Type":"application/json"},
    body:body?JSON.stringify(body):undefined});
  const data=await r.json().catch(()=>({}));
  if(!r.ok){
    toast(typeof data.detail==="string"?data.detail:"Ошибка "+r.status);
    return null;
  }
  return data;
}

async function refresh(){
  const [stats,tasks]=await Promise.all([
    fetch("/stats").then(r=>r.json()),
    fetch("/tasks").then(r=>r.json())]);
  state={stats,tasks};
  render();
}

function el(tag,text,css){
  const e=document.createElement(tag);
  if(text!==undefined)e.textContent=text;
  if(css)e.className=css;
  return e;
}

function button(label,url,method="POST"){
  const b=el("button",label,"ghost");
  b.onclick=async()=>{await api(method,url);await refresh();};
  return b;
}

function render(){
  const stats=$("stats");stats.replaceChildren();
  for(const [key,title,color] of COLS){
    const s=el("div",undefined,"stat");
    s.style.setProperty("--c",color);
    s.append(el("b",state.stats[key]||0),el("span",title));
    stats.append(s);
  }
  const board=$("board");board.replaceChildren();
  const tasks=[...state.tasks].sort((a,b)=>a.priority-b.priority||a.id-b.id);
  for(const [key,title] of COLS){
    const col=el("div",undefined,"col");
    col.append(el("h2",title));
    for(const t of tasks.filter(t=>t.status===key)){
      const card=el("div",undefined,"card");
      card.style.setProperty("--p",PRIO[t.priority]);
      card.append(el("div","#"+t.id+" "+t.payload));
      card.append(el("div","Приоритет "+t.priority+" · попыток: "+t.attempts,"meta"));
      const a=el("div",undefined,"actions");
      if(key==="running"){
        a.append(button("Выполнено","/tasks/"+t.id+"/complete"),
                 button("Упала","/tasks/"+t.id+"/fail"));
      }
      a.append(button("Удалить","/tasks/"+t.id,"DELETE"));
      card.append(a);
      col.append(card);
    }
    board.append(col);
  }
}

$("form").onsubmit=async e=>{
  e.preventDefault();
  const ok=await api("POST","/tasks",
    {payload:$("payload").value,priority:Number($("priority").value)});
  if(ok){$("payload").value="";await refresh();}
};

$("next").onclick=async()=>{await api("POST","/tasks/next");await refresh();};

$("clear").onclick=async()=>{
  if(!confirm("Удалить все задачи?"))return;
  await api("DELETE","/tasks");
  await refresh();
};

$("demo").onclick=async()=>{
  const btn=$("demo");
  if(demo){demo=false;return;}
  demo=true;btn.textContent="Остановить демо";
  for(let i=1;i<=8;i++){
    await api("POST","/tasks",
      {payload:"Задача "+i,priority:1+Math.floor(Math.random()*5)});
  }
  await refresh();
  while(demo){
    const t=await api("POST","/tasks/next");
    if(!t)break;
    await refresh();
    await new Promise(r=>setTimeout(r,1500));
    await api("POST","/tasks/"+t.id+(Math.random()<0.6?"/fail":"/complete"));
    await refresh();
  }
  demo=false;btn.textContent="Запустить демо";
};

render();
setInterval(()=>{if(!demo)refresh();},3000);
</script>
</body></html>
"""


def render_dashboard(stats: dict[str, int], tasks: list[Task]) -> str:
    """Собрать HTML-страницу с состоянием очереди."""
    data = {
        "stats": stats,
        "tasks": [
            {
                "id": t.id,
                "payload": t.payload,
                "priority": t.priority,
                "status": t.status.value,
                "attempts": t.attempts,
            }
            for t in tasks
        ],
    }
    initial = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return PAGE.replace("__INITIAL__", initial)
