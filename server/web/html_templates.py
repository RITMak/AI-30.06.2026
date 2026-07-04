"""All HTML templates for the MCP server."""

from config import chat_history

HTML_BASE = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>Task Manager MCP</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,sans-serif;background:#f5f5f5;color:#333;padding:20px}
.tabs{display:flex;gap:4px;margin-bottom:20px;background:#fff;border-radius:12px;padding:4px;box-shadow:0 2px 8px rgba(0,0,0,.08)}
.tab{padding:10px 24px;border:none;background:transparent;border-radius:8px;cursor:pointer;font-size:15px}
.tab.active{background:#007aff;color:#fff}
.panel{display:none}.panel.active{display:block}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.08)}
th,td{padding:12px 16px;text-align:left;border-bottom:1px solid #eee}
th{background:#fafafa;color:#666}
.status{padding:4px 10px;border-radius:20px;font-size:12px;font-weight:600}
.status-todo{background:#fff3cd;color:#856404}
.status-in_progress{background:#cce5ff;color:#004085}
.status-done{background:#d4edda;color:#155724}
.status-cancelled{background:#f8d7da;color:#721c24}
.changelog-btn{background:transparent;border:1px solid #ddd;border-radius:4px;padding:4px 8px;cursor:pointer;font-size:12px}
.changelog-popup{display:none;position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);background:#fff;border-radius:12px;padding:24px;box-shadow:0 8px 40px rgba(0,0,0,.2);z-index:1000;max-width:500px;width:90%;max-height:70vh;overflow-y:auto}
.changelog-popup.open,.overlay.open{display:block}
.overlay{display:none;position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,.3);z-index:999}
.cl-item{padding:8px 0;border-bottom:1px solid #eee;font-size:14px}
.cl-field{font-weight:600;color:#007aff}
.cl-old{color:#999;text-decoration:line-through}
.cl-new{color:#28a745;font-weight:600}
.chat-box{background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.08);display:flex;flex-direction:column;height:70vh}
.chat-msgs{flex:1;overflow-y:auto;padding:20px}
.chat-input-wrap{display:flex;padding:12px;border-top:1px solid #eee;gap:8px}
.chat-input-wrap input{flex:1;padding:10px 16px;border:1px solid #ddd;border-radius:8px;font-size:14px}
.chat-input-wrap button{padding:10px 20px;background:#007aff;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:14px}
.msg{margin-bottom:16px;padding:12px 16px;border-radius:12px;max-width:80%;line-height:1.5}
.msg-user{background:#007aff;color:#fff;margin-left:auto}
.msg-bot{background:#f0f0f0;color:#333;margin-right:auto}
.card{background:#fff;border-radius:12px;padding:24px;box-shadow:0 2px 8px rgba(0,0,0,.08);max-width:600px}
.card label{display:block;font-weight:600;margin-top:16px;margin-bottom:6px;font-size:14px}
.card select,.card input{width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:8px;font-size:14px}
.card button{margin-top:20px;padding:10px 24px;background:#007aff;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:15px}
.empty{text-align:center;padding:40px;color:#999}
.model-list{max-height:200px;overflow-y:auto;border:1px solid #ddd;border-radius:8px;margin-top:8px}
.model-item{padding:8px 12px;cursor:pointer;border-bottom:1px solid #eee;font-size:14px}
.model-item:hover{background:#f0f7ff}
.model-item.selected{background:#007aff;color:#fff}
.badge{font-size:11px;padding:2px 6px;border-radius:4px;margin-left:8px}
.badge-free{background:#d4edda;color:#155724}
.badge-paid{background:#f8d7da;color:#721c24}
.loading{text-align:center;padding:20px;color:#999}
.status-ok{color:#28a745;font-weight:600}
.api-key{font-family:monospace}
.notif-toast{position:fixed;top:20px;left:50%;transform:translateX(-50%);background:#007aff;color:#fff;padding:14px 28px;border-radius:14px;font-size:16px;z-index:9999;box-shadow:0 6px 20px rgba(0,0,0,.25);transition:opacity .3s;max-width:90%;text-align:center;pointer-events:none}
</style>
</head>
<body>
<script>
function requestNotifPerm(){if('Notification'in window&&Notification.permission==='default'){Notification.requestPermission()}}
function playBeep(){try{var a=new Audio('data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=');a.volume=.5;a.play()}catch(e){}}
function flashTitle(msg){if(document.hidden){var o=document.title;document.title='🔔 '+msg;setTimeout(function(){document.title=o},3000)}}
function showNotif(t,d){playBeep();flashTitle(t);if('Notification'in window&&Notification.permission==='granted'){try{new Notification('🔔 '+t,{body:d||''})}catch(e){}}
  var tt=document.createElement('div');tt.className='notif-toast';tt.textContent='🔔 '+t;document.body.appendChild(tt);setTimeout(function(){tt.style.opacity='0';setTimeout(function(){tt.remove()},400)},3000)}
function onFirstClick(){document.removeEventListener('click',onFirstClick);if('Notification'in window&&Notification.permission==='default')Notification.requestPermission()}
document.addEventListener('click',onFirstClick);
var es=null;
var serverOffset=0;
function connectSSE(){if(es)es.close();es=new EventSource('/events');es.onmessage=function(e){try{var d=JSON.parse(e.data);if(d.type=='init'){serverOffset=new Date(d.server_time).getTime()-Date.now();if(typeof renderTasks==='function')renderTasks(d.tasks);}else if(d.type=='reminder_fired'){showNotif(d.task.title,d.task.description||'');if(typeof refreshReminders==='function')refreshReminders();}else if(d.type=='summary_ready'){if(typeof refreshReminders==='function')refreshReminders();}}catch(x){}};}
connectSSE();
</script>"""

HTML_TASKS = HTML_BASE + """
<div class="tabs">
  <button class="tab active" onclick="window.location.href='/'">📋 Задачи</button>
  <button class="tab" onclick="window.location.href='/reminders'">🔔 Напоминания</button>
  <button class="tab" onclick="window.location.href='/chat'">💬 Чат</button>
  <button class="tab" onclick="window.location.href='/settings'">⚙️ Настройки</button>
</div>
<div id="panel-tasks" class="panel active"></div>
<div class="overlay" id="overlay" onclick="closeChangelog()"></div>
<div class="changelog-popup" id="changelog-popup"><h3>📜 История изменений</h3><div id="changelog-content"></div><button onclick="closeChangelog()">Закрыть</button></div>
<script>
function refreshTasks(){var x=new XMLHttpRequest();x.open('GET','/events?poll=1',true);x.onload=function(){try{var d=JSON.parse(x.responseText);if(d.server_time) serverOffset=new Date(d.server_time).getTime()-Date.now();if(d.tasks) renderTasks(d.tasks);}catch(e){}};x.send();}
function fmtDate(dateStr){var parts=dateStr.split('-');var d=new Date(+parts[0],+parts[1]-1,+parts[2]);var now=new Date(Date.now()+serverOffset);var today=new Date(now.getFullYear(),now.getMonth(),now.getDate());var tomorrow=new Date(today);tomorrow.setDate(tomorrow.getDate()+1);var yesterday=new Date(today);yesterday.setDate(yesterday.getDate()-1);var diff=Math.round((d-today)/86400000);if(diff===0) return '📅 Сегодня, '+d.toLocaleDateString('ru-RU',{day:'numeric',month:'long',year:'numeric'});if(diff===1) return '📅 Завтра, '+d.toLocaleDateString('ru-RU',{day:'numeric',month:'long',year:'numeric'});if(diff===-1) return '📅 Вчера, '+d.toLocaleDateString('ru-RU',{day:'numeric',month:'long',year:'numeric'});return '📅 '+d.toLocaleDateString('ru-RU',{day:'numeric',month:'long',year:'numeric'});}
function isPast(task){if(!task.scheduled_date) return false;var now=new Date(Date.now()+serverOffset);var d=task.scheduled_date;if(task.scheduled_time){var t=task.scheduled_time.split(':');var taskDate=new Date(+d.split('-')[0],+d.split('-')[1]-1,+d.split('-')[2],+t[0],+t[1]);return taskDate<now;}var taskDate=new Date(+d.split('-')[0],+d.split('-')[1]-1,+d.split('-')[2],23,59);return taskDate<now&&task.status!=='done';}
function renderTasks(tasks){var h='';if(!tasks||!tasks.length){h='<div class="empty">📋 Нет задач. Создайте через чат!</div>';document.getElementById('panel-tasks').innerHTML=h;return;}var groups={};for(var i=0;i<tasks.length;i++){var d=tasks[i].scheduled_date||'0000-00-00';if(!groups[d]) groups[d]=[];groups[d].push(tasks[i]);}var sortedDates=Object.keys(groups).sort();for(var di=0;di<sortedDates.length;di++){var date=sortedDates[di];if(date==='0000-00-00') continue;var dayTasks=groups[date];var pastCount=0;for(var ti=0;ti<dayTasks.length;ti++){if(isPast(dayTasks[ti]))pastCount++;}var allPast=(pastCount===dayTasks.length);h+='<div class="day-group'+(allPast?' day-past':'')+'">';h+='<div class="day-header">'+fmtDate(date)+'</div>';for(var ti=0;ti<dayTasks.length;ti++){var t=dayTasks[ti];var s=t.status||'todo';var past=isPast(t)?' task-past':'';var timeHtml='';if(t.scheduled_time){timeHtml='<span class="task-time">'+t.scheduled_time+'</span>';}else{timeHtml='<span class="task-time task-allday">📅 Весь день</span>';}h+='<div class="task-row'+past+'" data-date="'+t.scheduled_date+'">';h+='<div class="task-left">'+timeHtml+'<span class="task-title">'+(t.title||'')+'</span></div>';h+='<div class="task-right">';h+='<span class="status status-'+s+'">'+s+'</span>';h+='<span class="priority priority-'+t.priority+'">'+(t.priority||'')+'</span>';h+='<button class="changelog-btn" onclick="showChangelog('+t.id+')">📜</button>';h+='</div></div>';if(t.description){h+='<div class="task-desc'+(past?' task-past':'')+'">'+(t.description||'')+'</div>';}}h+='</div>';}document.getElementById('panel-tasks').innerHTML=h;}
function showChangelog(id){var x=new XMLHttpRequest();x.open('GET','/events?poll=1',true);x.onload=function(){try{var d=JSON.parse(x.responseText);var tasks=d.tasks||[];var task=null;for(var i=0;i<tasks.length;i++){if(tasks[i].id===id)task=tasks[i]}var h='';if(!task||!task.changelog||!task.changelog.length){h='<div class="empty">Нет изменений</div>'}else{for(var i=0;i<task.changelog.length;i++){var c=task.changelog[i];h+='<div class="cl-item"><span class="cl-field">'+c.field+'</span>: <span class="cl-old">'+(c.old||'')+'</span> → <span class="cl-new">'+(c.new||'')+'</span> <span style="color:#999;font-size:12px">'+c.at+'</span></div>';}}document.getElementById('changelog-content').innerHTML=h;document.getElementById('changelog-popup').classList.add('open');document.getElementById('overlay').classList.add('open');}catch(e){}};x.send();}
function closeChangelog(){document.getElementById('changelog-popup').classList.remove('open');document.getElementById('overlay').classList.remove('open');}
function recheckPast(){var now=Date.now()+serverOffset;var rows=document.querySelectorAll('.task-row');for(var i=0;i<rows.length;i++){var row=rows[i];var timeEl=row.querySelector('.task-time');if(!timeEl) continue;var isAllDay=timeEl.classList.contains('task-allday');var txt=timeEl.textContent;if(!isAllDay&&!txt) continue;var taskDate=row.getAttribute('data-date')||'';if(!taskDate) continue;var d=taskDate.split('-');var past=false;if(isAllDay){var d2=new Date(+d[0],+d[1]-1,+d[2],23,59);past=d2<now;}else{var tm=txt.split(':');if(tm.length<2) continue;var d2=new Date(+d[0],+d[1]-1,+d[2],+tm[0],+tm[1]);past=d2<now;}if(past&&!row.classList.contains('task-past')){row.classList.add('task-past');}else if(!past&&row.classList.contains('task-past')){row.classList.remove('task-past');}}}
setInterval(recheckPast,60000);
</script>
<style>
.day-group{margin-bottom:20px;background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.08);overflow:hidden}
.day-group.day-past{opacity:.6}
.day-header{padding:12px 16px;background:#f8f9fa;font-weight:700;font-size:15px;color:#333;border-bottom:1px solid #eee}
.task-row{display:flex;align-items:center;justify-content:space-between;padding:10px 16px;border-bottom:1px solid #f0f0f0;transition:opacity .3s}
.task-row:last-child{border-bottom:none}
.task-row.task-past{opacity:.45}
.task-left{display:flex;align-items:center;gap:12px;flex:1}
.task-right{display:flex;align-items:center;gap:8px;flex-shrink:0}
.task-time{background:#e8f4fd;color:#0066cc;padding:2px 8px;border-radius:4px;font-size:12px;font-weight:600;white-space:nowrap;min-width:45px;text-align:center}
.task-time.task-allday{background:#fff3cd;color:#856404}
.task-title{font-size:14px;font-weight:500}
.task-desc{padding:0 16px 10px 73px;font-size:12px;color:#888}
.task-desc.task-past{opacity:.45}
</style>
</body></html>"""

HTML_SETTINGS = HTML_BASE + """
<div class="tabs">
  <button class="tab" onclick="window.location.href='/'">📋 Задачи</button>
  <button class="tab" onclick="window.location.href='/reminders'">🔔 Напоминания</button>
  <button class="tab" onclick="window.location.href='/chat'">💬 Чат</button>
  <button class="tab active" onclick="window.location.href='/settings'">⚙️ Настройки</button>
</div>
<div class="card" style="margin:0 auto">
  <h2>⚙️ Настройки</h2>
  <label>Провайдер</label>
  <select id="provider-select" onchange="changeProvider()">
    <option value="deepseek">DeepSeek</option>
    <option value="openrouter">OpenRouter</option>
  </select>
  <label>API ключ</label>
  <input type="password" id="api-key-input" placeholder="sk-...">
  <button onclick="saveApiKey()">💾 Сохранить ключ</button>
  <span id="key-status" style="margin-left:8px;font-size:14px"></span>
  <hr style="margin:20px 0;border:none;border-top:1px solid #eee">
  <label>Модель</label>
  <div id="model-list" class="model-list"></div>
  <label><input type="checkbox" id="free-only-checkbox" onchange="loadModels()"> Показать только бесплатные</label>
  <button onclick="saveModel()" id="save-model-btn" disabled>💾 Сохранить модель</button>
  <span id="model-status" style="margin-left:8px;font-size:14px"></span>
</div>
<script>
var savedProvider='';
async function loadSettings(){try{var r=await fetch('/api/settings?_t='+Date.now());var d=await r.json();savedProvider=d.provider||'deepseek';document.getElementById('provider-select').value=d.provider||'deepseek';document.getElementById('api-key-input').value=d.api_keys?.[(d.provider||'deepseek').toUpperCase()]||'';document.getElementById('free-only-checkbox').checked=d.show_free_only||false;document.getElementById('key-status').textContent=d.api_keys?.[(d.provider||'deepseek').toUpperCase()]?'✅ Ключ сохранён':'';if(d.api_keys?.[(d.provider||'deepseek').toUpperCase()]){document.getElementById('save-model-btn').disabled=false;loadModels();}}catch(e){document.getElementById('key-status').textContent='❌ '+e.message;}}
async function loadModels(){try{var free=document.getElementById('free-only-checkbox').checked;var r=await fetch('/api/models?free_only='+free+'&provider='+document.getElementById('provider-select').value+'&_t='+Date.now());var d=await r.json();var list=document.getElementById('model-list');list.innerHTML='<div class="loading">Загрузка...</div>';if(d.error){list.innerHTML='<div class="empty">Ошибка: '+d.error+'</div>';return;}if(!d.models||!d.models.length){list.innerHTML='<div class="empty">Нет моделей</div>';return;}var h='';for(var m of d.models){var sel=(m.id===d.current)?' selected':'';var badge=m.free?' <span class="badge badge-free">free</span>':' <span class="badge badge-paid">paid</span>';h+='<div class="model-item'+sel+'" data-model="'+m.id+'" onclick="selectModel(this)">'+m.id+badge+'</div>';}list.innerHTML=h;}catch(e){document.getElementById('model-list').innerHTML='<div class="empty">Ошибка: '+e.message+'</div>';}}
function selectModel(el){document.querySelectorAll('.model-item').forEach(function(e){e.classList.remove('selected')});el.classList.add('selected');}
function changeProvider(){document.getElementById('api-key-input').value='';document.getElementById('key-status').textContent='';document.getElementById('save-model-btn').disabled=true;document.getElementById('model-list').innerHTML='<div class="empty">Сначала сохраните ключ</div>';document.getElementById('model-status').textContent='';}
async function saveApiKey(){var provider=document.getElementById('provider-select').value;var key=document.getElementById('api-key-input').value;if(!key){document.getElementById('key-status').textContent='❌ Введите ключ';return;}try{var body=JSON.stringify({provider:provider,api_keys:{[provider.toUpperCase()]:key}});var r=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:body});var d=await r.json();if(d.status==='saved'){document.getElementById('key-status').textContent='✅ Ключ сохранён';savedProvider=provider;document.getElementById('save-model-btn').disabled=false;document.getElementById('model-status').textContent='';loadModels();}else{document.getElementById('key-status').textContent='❌ Ошибка';}}catch(e){document.getElementById('key-status').textContent='❌ '+e.message;}}
async function saveModel(){var free=document.getElementById('free-only-checkbox').checked;var model=document.querySelector('.model-item.selected');var modelId=model?model.textContent.trim().split(' ')[0]:'';if(!modelId){document.getElementById('model-status').textContent='❌ Выберите модель';return;}var body=JSON.stringify({model:modelId,show_free_only:free});var r=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:body});var d=await r.json();document.getElementById('model-status').textContent=d.status==='saved'?'✅ Модель сохранена':'❌ Ошибка';}
loadSettings();
</script>
</body></html>"""

HTML_REMINDERS = HTML_BASE + """
<div class="tabs">
  <button class="tab" onclick="window.location.href='/'">📋 Задачи</button>
  <button class="tab" onclick="window.location.href='/reminders'">🔔 Напоминания</button>
  <button class="tab" onclick="window.location.href='/chat'">💬 Чат</button>
  <button class="tab" onclick="window.location.href='/settings'">⚙️ Настройки</button>
</div>
<div id="panel-reminders" class="panel active"></div>
<div class="overlay" id="overlay" onclick="closePopup()"></div>
<div class="changelog-popup" id="summary-popup"><h3>📊 Сводка задач</h3><div id="summary-content"></div><button onclick="closePopup()">Закрыть</button></div>
<script>
function refreshReminders(){var x=new XMLHttpRequest();x.open('GET','/api/reminders/pending',true);x.onload=function(){try{var list=JSON.parse(x.responseText);renderReminders(list);}catch(e){}};x.send();}
function renderReminders(list){var h='';if(!list||!list.length){h='<div class="empty">🔔 Нет активных напоминаний</div>';}else{h='<table><tr><th>ID</th><th>Заголовок</th><th>Время</th><th>Статус</th></tr>';for(var i=0;i<list.length;i++){var r=list[i];var at=r.scheduled_at||'';h+='<tr><td>'+r.id+'</td><td>'+r.title+'</td><td>'+at+'</td><td><span class="status-ok">🔔 Сработало</span></td></tr>';}h+='</table>';}h+='<button onclick="showSummary()" style="margin-top:16px;padding:10px 20px;background:#007aff;color:#fff;border:none;border-radius:8px;cursor:pointer">📊 Сводка задач</button>';document.getElementById('panel-reminders').innerHTML=h;}
function showSummary(){var x=new XMLHttpRequest();x.open('GET','/api/summary',true);x.onload=function(){try{var d=JSON.parse(x.responseText);var h='';if(d.error){h='<div class="empty">Ошибка</div>';}else{h='<div class="cl-item">Всего задач: <b>'+d.total+'</b></div>';h+='<div class="cl-item">По статусам: <b>'+JSON.stringify(d.by_status)+'</b></div>';h+='<div class="cl-item">Просрочено: <b>'+d.overdue+'</b></div>';h+='<div class="cl-item">На сегодня: <b>'+d.today_tasks+'</b></div>';}document.getElementById('summary-content').innerHTML=h;document.getElementById('summary-popup').classList.add('open');document.getElementById('overlay').classList.add('open');}catch(e){}};x.send();}
function closePopup(){document.getElementById('summary-popup').classList.remove('open');document.getElementById('overlay').classList.remove('open');}
refreshReminders();
</script>
</body></html>"""

def render_chat_html():
    """Render chat page with history."""
    msgs = ''
    for entry in chat_history[-50:]:
        role = 'msg-user' if entry['role'] == 'user' else 'msg-bot'
        txt = entry["text"].replace('&', chr(38) + 'amp;').replace('<', chr(38) + 'lt;').replace('>', chr(38) + 'gt;')
        msgs += '<div class="msg ' + role + '"><div>' + txt + '</div></div>'
    if not msgs:
        msgs = '<div class="msg msg-bot"><div>Привет! Я могу управлять задачами. Напиши, что нужно сделать.</div></div>'
    chat_template = HTML_BASE + """
<div class="tabs">
  <button class="tab" onclick="window.location.href='/'">📋 Задачи</button>
  <button class="tab" onclick="window.location.href='/reminders'">🔔 Напоминания</button>
  <button class="tab active" onclick="window.location.href='/chat'">💬 Чат</button>
  <button class="tab" onclick="window.location.href='/settings'">⚙️ Настройки</button>
</div>
<div class="chat-box">
  <div class="chat-msgs" id="chat-msgs">__MSGS_PLACEHOLDER__</div>
  <div class="chat-input-wrap">
    <input type="text" id="chat-input" placeholder="Напиши сообщение..." onkeydown="if(event.key=='Enter')sendMessage()">
    <button onclick="sendMessage()">Отправить</button>
  </div>
</div>
<script>
function addMessage(r,t){var d=document.getElementById('chat-msgs');var m=document.createElement('div');m.className='msg '+(r=='user'?'msg-user':'msg-bot');var c=document.createElement('div');c.textContent=t;m.appendChild(c);d.appendChild(m);d.scrollTop=d.scrollHeight;}
function sendMessage(){var i=document.getElementById('chat-input');var t=i.value.trim();if(!t)return;addMessage('user',t);i.value='';var x=new XMLHttpRequest();x.open('POST','/chat',true);x.setRequestHeader('Content-Type','application/json');x.onload=function(){try{var d=JSON.parse(x.responseText);addMessage('bot',d.response||'Ошибка')}catch(e){addMessage('bot','Ошибка: '+e.message)}};x.onerror=function(){addMessage('bot','Ошибка сети')};x.send(JSON.stringify({message:t}));}
</script>
</body></html>"""
    return chat_template.replace('__MSGS_PLACEHOLDER__', msgs)