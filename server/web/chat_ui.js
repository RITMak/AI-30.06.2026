// Chat Server UI — читаемый код

function requestNotifPerm() {
  if ('Notification' in window && Notification.permission === 'default') {
    Notification.requestPermission();
  }
}

function playBeep() {
  try {
    var a = new Audio('data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=');
    a.volume = 0.5;
    a.play();
  } catch(e) {}
}

function showNotif(t, d) {
  playBeep();
  if ('Notification' in window && Notification.permission === 'granted') {
    try { new Notification('\ud83d\udd14 ' + t, { body: d || '' }) } catch(e) {}
  }
  var tt = document.createElement('div');
  tt.className = 'toast';
  tt.textContent = '\ud83d\udd14 ' + t;
  document.body.appendChild(tt);
  setTimeout(function() {
    tt.style.opacity = '0';
    setTimeout(function() { tt.remove() }, 400);
  }, 3000);
}

function onFirstClick() {
  document.removeEventListener('click', onFirstClick);
  if ('Notification' in window && Notification.permission === 'default') {
    Notification.requestPermission();
  }
}

document.addEventListener('click', onFirstClick);

try {
  var es = new EventSource('http://localhost:8082/events');
  es.onmessage = function(e) {
    try {
      var d = JSON.parse(e.data);
      if (d.type == 'reminder_fired' && d.data) {
        showNotif(d.data.title || 'Reminder!', d.data.description || '');
      }
    } catch(x) {}
  };
} catch(x) {}

function switchTab(t) {
  document.querySelectorAll('.panel').forEach(function(e) { e.classList.remove('active') });
  document.querySelectorAll('.tab').forEach(function(e) { e.classList.remove('active') });
  document.getElementById('panel-' + t).classList.add('active');
  event.target.classList.add('active');
}

var msgs = document.getElementById('chat-msgs');
msgs.scrollTop = msgs.scrollHeight;

function sendMessage() {
  var i = document.getElementById('chat-input');
  var t = i.value.trim();
  if (!t) return;
  addMsg('user', t);
  i.value = '';
  var x = new XMLHttpRequest();
  x.open('POST', '/chat', true);
  x.setRequestHeader('Content-Type', 'application/json');
  x.onload = function() {
    try {
      var d = JSON.parse(x.responseText);
      addMsg('bot', d.response || 'Error');
    } catch(e) {
      addMsg('bot', 'Error: ' + e.message);
    }
  };
  x.onerror = function() {
    addMsg('bot', 'Network error');
  };
  x.send(JSON.stringify({ message: t }));
}

function addMsg(r, txt) {
  var d = document.createElement('div');
  d.className = 'msg ' + (r == 'user' ? 'msg-user' : 'msg-bot');
  var c = document.createElement('div');
  c.textContent = txt;
  d.appendChild(c);
  document.getElementById('chat-msgs').appendChild(d);
  d.scrollIntoView({ behavior: 'smooth' });
}

function $(id) {
  return document.getElementById(id);
}

function showRagResult(html) {
  $('rag-result').innerHTML = html;
}

function hideRagCompare() {
  $('rag-compare').innerHTML = '';
}

async function askRag() {
  var q = $('rag-input').value.trim();
  if (!q) { showRagResult('<div class="status err">\u0412\u0432\u0435\u0434\u0438 \u0432\u043e\u043f\u0440\u043e\u0441</div>'); return; }
  var m = $('rag-mode').value;
  showRagResult('<div class="loading">\u0414\u0443\u043c\u0430\u044e...</div>');
  hideRagCompare();
  try {
    var r = await fetch('/rag/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: q, mode: m })
    });
    var d = await r.json();
    var h = '<div style="background:#f0f0f0;padding:12px;border-radius:8px;margin-top:8px;line-height:1.5">' + escapeHtml(d.response || 'Error') + '</div>';
    if (m == 'with_rag' && d.sources && d.sources.length) {
      h += '<div style="margin-top:8px;font-size:13px;color:#666"><b>\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a\u0438:</b><br>' +
        d.sources.map(function(s) { return '<span>\ud83d\udcc4 ' + escapeHtml(s) + '</span>' }).join('<br>') + '</div>';
    }
    showRagResult(h);
  } catch(e) {
    showRagResult('<div class="status err">' + e.message + '</div>');
  }
}

async function compareRag() {
  var q = $('rag-input').value.trim();
  if (!q) { showRagResult('<div class="status err">\u0412\u0432\u0435\u0434\u0438 \u0432\u043e\u043f\u0440\u043e\u0441</div>'); return; }
  showRagResult('<div class="loading">\u0421\u0440\u0430\u0432\u043d\u0438\u0432\u0430\u044e...</div>');
  hideRagCompare();
  try {
    var r1 = await fetch('/rag/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: q, mode: 'no_rag' }) });
    var d1 = await r1.json();
    var r2 = await fetch('/rag/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: q, mode: 'with_rag' }) });
    var d2 = await r2.json();
    var h = '<div style="display:flex;gap:12px;margin-top:8px">';
    h += '<div style="flex:1;background:#fff3cd;padding:12px;border-radius:8px;line-height:1.5"><b>\ud83d\udcdb \u0411\u0435\u0437 RAG:</b><br>' + escapeHtml(d1.response || 'Error') + '</div>';
    h += '<div style="flex:1;background:#d4edda;padding:12px;border-radius:8px;line-height:1.5"><b>\ud83d\udcda \u0421 RAG:</b><br>' + escapeHtml(d2.response || 'Error') + '</div>';
    h += '</div>';
    if (d2.sources && d2.sources.length) {
      h += '<div style="margin-top:8px;font-size:13px;color:#666"><b>\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a\u0438 RAG:</b><br>' +
        d2.sources.map(function(s) { return '<span>\ud83d\udcc4 ' + escapeHtml(s) + '</span>' }).join('<br>') + '</div>';
    }
    showRagResult('');
    $('rag-compare').innerHTML = h;
  } catch(e) {
    showRagResult('<div class="status err">' + e.message + '</div>');
  }
}

function escapeHtml(s) {
  return s.replace(/&/g, '&').replace(/</g, '<').replace(/>/g, '>').replace(/"/g, '"');
}

function esc(s) {
  return escapeHtml(String(s));
}

function mdToHtml(s) {
  return String(s)
    .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
    .replace(/\*(.+?)\*/g, '<i>$1</i>')
    .replace(/\n/g, '<br>');
}

function stripMarkdown(s) {
  return String(s).replace(/\*\*(.+?)\*\*/g, '$1').replace(/\*(.+?)\*/g, '$1');
}

async function runSingle(idx, mode) {
  try {
    var r = await fetch('/rag/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: window._evalQs[idx].question, mode: mode }) });
    var d = await r.json();
    var g = await gradeAnswer(d.response || '', window._evalQs[idx].expected);
    $('eq-' + idx).innerHTML += '<br><span style="background:#e8f5e9;padding:2px 6px;border-radius:4px;font-size:12px">\ud83d\udd04 ' + g + ' ' + mdToHtml(esc(d.response || '')) + '</span>';
  } catch(e) {
    alert('\u041e\u0448\u0438\u0431\u043a\u0430: ' + e.message);
  }
}

async function runEval() {
  var btn = $('eval-btn'), st = $('eval-status'), rl = $('eval-results');
  btn.disabled = true;
  btn.textContent = '\u23f3 \u0412\u044b\u043f\u043e\u043b\u043d\u044f\u0435\u0442\u0441\u044f...';
  st.innerHTML = '<div class="loading">\u0417\u0430\u0433\u0440\u0443\u0436\u0430\u044e \u0432\u043e\u043f\u0440\u043e\u0441\u044b...</div>';
  rl.innerHTML = '';
  var startAll = Date.now();
  var globalTimer = setInterval(function() {
    var pr = $('eval-progress');
    if (!pr) return;
    var sec = Math.floor((Date.now() - startAll) / 1000);
    var m = Math.floor(sec / 60), s = sec % 60;
    var t = m > 0 ? m + '\u043c ' + s + '\u0441' : sec + '\u0441';
    var bar = pr.querySelector('.bar');
    if (bar) bar.textContent = '\u23f1 ' + t;
  }, 1000);
  try {
    var r = await fetch('/rag/questions');
    var d = await r.json();
    var qs = d.questions || [];
    window._evalQs = qs;
    var h = '<div id="eval-progress" style="margin-bottom:12px;font-size:14px"></div><div id="eval-log"></div><div id="eval-summary" style="margin-top:16px"></div>';
    rl.innerHTML = h;
    var log = $('eval-log'), pr = $('eval-progress');
    var noOk = 0, noPart = 0, noMiss = 0, withOk = 0, withPart = 0, withMiss = 0;
    // init progress bar
    pr.innerHTML = '<div style="display:flex;align-items:center;gap:8px"><div style="flex:1;height:8px;background:#e0e0e0;border-radius:4px"><div id="eval-bar-fill" style="height:8px;background:#007aff;border-radius:4px;width:0%"></div></div><span class="bar">0/' + qs.length + ' \u23f1 0\u0441</span></div>';
    for (var i = 0; i < qs.length; i++) {
      var q = qs[i];
      // update progress
      var fill = $('eval-bar-fill');
      if (fill) fill.style.width = (i / qs.length * 100) + '%';
      var bar = pr.querySelector('.bar');
      if (bar) bar.textContent = (i + 1) + '/' + qs.length + ' \u23f1 ' + Math.floor((Date.now() - startAll) / 1000) + '\u0441';
      // create block for this question - APPEND, not innerHTML
      var block = document.createElement('div');
      block.id = 'eb-' + i;
      block.style.cssText = 'margin-bottom:16px;padding:12px;border-radius:8px;background:#fff;box-shadow:0 1px 4px rgba(0,0,0,.08)';
      // header: question + expected
      var header = document.createElement('div');
      header.innerHTML = '<b>\u0412\u043e\u043f\u0440\u043e\u0441 ' + (i + 1) + ':</b> ' + esc(q.question) + '<br><span style="color:#666;font-size:13px">\u041e\u0436\u0438\u0434\u0430\u043d\u0438\u0435: ' + esc(q.expected) + '</span>';
      block.appendChild(header);
      // body: results for no_rag and with_rag
      var body = document.createElement('div');
      body.id = 'eq-' + i;
      body.style.marginTop = '8px';
      block.appendChild(body);
      log.appendChild(block);
      // --- no_rag ---
      var bodyEl = $('eq-' + i);
      bodyEl.innerHTML = '<span style="color:#999">\ud83d\udcdb \u0411\u0435\u0437 RAG... \u23f3</span>';
      var tStart = Date.now();
      var noTimer = setInterval(function(idx, start) {
        return function() {
          var e = $('eq-' + idx);
          if (e) {
            var sec = Math.floor((Date.now() - start) / 1000);
            e.innerHTML = '<span style="color:#999">\ud83d\udcdb \u0411\u0435\u0437 RAG... \u23f3 ' + sec + '\u0441</span>';
          }
        }
      }(i, tStart), 1000);
      var r1, respNo, gradeNo, tNoSec;
      try {
        var r1resp = await fetch('/rag/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: q.question, mode: 'no_rag' }) });
        r1 = await r1resp.json();
      } catch(e) {
        clearInterval(noTimer);
        bodyEl.innerHTML = '<span style="color:#d32f20">\ud83d\udd34 \u041e\u0448\u0438\u0431\u043a\u0430 \u0431\u0435\u0437 RAG: ' + e.message + ' <button onclick="runSingle(' + i + ',\'no_rag\')" style="padding:2px 8px;font-size:12px;margin-left:4px;background:#666;color:#fff;border:none;border-radius:4px;cursor:pointer">\ud83d\udd04</button></span>';
        continue;
      }
      clearInterval(noTimer);
      respNo = r1.response || '';
      gradeNo = await gradeAnswer(respNo, q.expected);
      if (gradeNo == '\u2705 exact') noOk++;
      else if (gradeNo == '\ud83d\udfe1 partial') noPart++;
      else noMiss++;
      tNoSec = Math.floor((Date.now() - tStart) / 1000);
      bodyEl.innerHTML = '<span style="color:#999">\ud83d\udcdb \u0411\u0435\u0437 RAG:</span> ' + gradeNo + ' <span style="color:#666;font-size:13px">' + mdToHtml(esc(respNo)) + '</span> <span style="color:#999;font-size:11px">(' + tNoSec + '\u0441)</span><br>';
      // --- with_rag ---
      var tStart2 = Date.now();
      bodyEl.innerHTML += '<span style="color:#999">\ud83d\udcda \u0421 RAG... \u23f3 <span id="t-with-' + i + '">0\u0441</span></span>';
      var withTimer = setInterval(function(idx, start) {
        return function() {
          var e = $('t-with-' + idx);
          if (e) e.textContent = Math.floor((Date.now() - start) / 1000) + '\u0441'
        }
      }(i, tStart2), 1000);
      var r2, respWith, gradeWith, tWithSec;
      try {
        var r2resp = await fetch('/rag/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: q.question, mode: 'with_rag' }) });
        r2 = await r2resp.json();
      } catch(e) {
        clearInterval(withTimer);
        bodyEl.innerHTML += '<br><span style="color:#d32f20">\ud83d\udd34 \u041e\u0448\u0438\u0431\u043a\u0430 \u0441 RAG: ' + e.message + ' <button onclick="runSingle(' + i + ',\'with_rag\')" style="padding:2px 8px;font-size:12px;margin-left:4px;background:#666;color:#fff;border:none;border-radius:4px;cursor:pointer">\ud83d\udd04</button></span>';
        continue;
      }
      clearInterval(withTimer);
      respWith = r2.response || '';
      var srcs = r2.sources || [];
      gradeWith = await gradeAnswer(respWith, q.expected);
      if (gradeWith == '\u2705 exact') withOk++;
      else if (gradeWith == '\ud83d\udfe1 partial') withPart++;
      else withMiss++;
      tWithSec = Math.floor((Date.now() - tStart2) / 1000);
      var sHtml = '';
      if (srcs.length) {
        sHtml = '<div style="font-size:12px;color:#666;margin-top:4px">\ud83d\udcc4 ' + srcs.map(function(s) { return esc(s.split('/').pop()) }).join(', ') + '</div>';
      }
      bodyEl.innerHTML = '<span style="color:#999">\ud83d\udcdb \u0411\u0435\u0437 RAG:</span> ' + gradeNo + ' <span style="color:#666;font-size:13px">' + mdToHtml(esc(respNo)) + '</span> <span style="color:#999;font-size:11px">(' + tNoSec + '\u0441)</span><br><span style="color:#999">\ud83d\udcda \u0421 RAG:</span> ' + gradeWith + ' <span style="color:#666;font-size:13px">' + mdToHtml(esc(respWith)) + '</span> <span style="color:#999;font-size:11px">(' + tWithSec + '\u0441)</span>' + sHtml;
    }
    // all done
    clearInterval(globalTimer);
    var totalSec = Math.floor((Date.now() - startAll) / 1000);
    var fill = $('eval-bar-fill');
    if (fill) fill.style.width = '100%';
    var bar = pr.querySelector('.bar');
    if (bar) bar.textContent = '\u2705 ' + qs.length + '/' + qs.length + ' \u23f1 ' + totalSec + '\u0441';
    var summary = '<div style="padding:12px;background:#f0f0f0;border-radius:8px;font-weight:600">\ud83d\udcdb \u0411\u0435\u0437 RAG: \u2705=' + noOk + ' \ud83d\udfe1=' + noPart + ' \u274c=' + noMiss + '&nbsp;&nbsp;|&nbsp;&nbsp;\ud83d\udcda \u0421 RAG: \u2705=' + withOk + ' \ud83d\udfe1=' + withPart + ' \u274c=' + withMiss + '&nbsp;&nbsp;\u23f1 ' + (totalSec > 60 ? Math.floor(totalSec / 60) + '\u043c ' + totalSec % 60 + '\u0441' : totalSec + '\u0441') + '</div>';
    $('eval-summary').innerHTML = summary;
    st.innerHTML = '<div class="status ok">\u2705 \u041f\u0440\u043e\u0432\u0435\u0440\u043a\u0430 \u0437\u0430\u0432\u0435\u0440\u0448\u0435\u043d\u0430 (' + totalSec + '\u0441)</div>';
  } catch(e) {
    clearInterval(globalTimer);
    st.innerHTML = '<div class="status err">\ud83d\udd34 \u041e\u0448\u0438\u0431\u043a\u0430: ' + e.message + '</div>';
  } finally {
    btn.disabled = false;
    btn.textContent = '\ud83d\ude80 \u0417\u0430\u043f\u0443\u0441\u0442\u0438\u0442\u044c \u043f\u0440\u043e\u0432\u0435\u0440\u043a\u0443 \u043f\u043e 10 \u0432\u043e\u043f\u0440\u043e\u0441\u0430\u043c';
  }
}

async function gradeAnswer(answer, expected) {
  try {
    var r = await fetch('/rag/grade', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ expected: expected, answer: answer }) });
    var d = await r.json();
    var g = d.grade || 'miss';
    if (g == 'exact') return '\u2705 exact';
    if (g == 'partial') return '\ud83d\udfe1 partial';
    return '\u274c miss';
  } catch(e) {
    return '\u274c miss';
  }
}

function toggleModelSection(show) { $('model-section').style.display = show ? 'block' : 'none'; }

async function loadSettings() {
  try {
    var r = await fetch('/api/settings');
    var d = await r.json();
    $('provider-select').value = d.provider || 'deepseek';
    await applyProvider();
  } catch(e) {}
}

function onProviderChange() {
  toggleModelSection(false);
  $('model-select').innerHTML = '<option value="">---</option>';
  $('model-status-load').textContent = '';
  applyProvider();
}

async function applyProvider() {
  try {
    var r = await fetch('/api/settings');
    var d = await r.json();
    var p = $('provider-select').value;
    var keys = d.api_keys || {};
    $('api-key-input').value = keys[p.toUpperCase()] || '';
    var hasKey = !!keys[p.toUpperCase()];
    $('key-status').textContent = hasKey ? '\u2705 \u041a\u043b\u044e\u0447 \u0441\u043e\u0445\u0440\u0430\u043d\u0451\u043d' : '';
    toggleModelSection(hasKey);
    if (hasKey) { await refreshModelSelect(d.model || ''); }
  } catch(e) {}
}

async function refreshModelSelect(currentModel) {
  var sel = $('model-select');
  sel.innerHTML = '<option value="">--- \u0432\u044b\u0431\u0435\u0440\u0438 \u043c\u043e\u0434\u0435\u043b\u044c ---</option>';
  try {
    var p = $('provider-select').value;
    var free = $('show-free').checked;
    var r = await fetch('/api/models?provider=' + p + '&free_only=' + free);
    var d = await r.json();
    if (d.models && d.models.length) {
      for (var m of d.models) {
        var o = document.createElement('option');
        o.value = m.id;
        o.textContent = (m.free ? '\ud83c\udd93 ' : '') + m.name;
        if (m.id === currentModel) o.selected = true;
        sel.appendChild(o);
      }
      $('model-status-load').textContent = '\u2705 ' + d.models.length;
      toggleModelSection(true);
    } else {
      $('model-status-load').textContent = '\u274c ' + (d.error || '\u043d\u0435\u0442 \u043c\u043e\u0434\u0435\u043b\u0435\u0439');
    }
  } catch(e) {
    $('model-status-load').textContent = '\u274c ' + e.message;
  }
}

async function loadModels() {
  var p = $('provider-select').value;
  var free = $('show-free').checked;
  $('model-status-load').textContent = '\u23f3...';
  try {
    var r = await fetch('/api/models?provider=' + p + '&free_only=' + free);
    var d = await r.json();
    var sel = $('model-select');
    sel.innerHTML = '<option value="">--- \u0432\u044b\u0431\u0435\u0440\u0438 \u043c\u043e\u0434\u0435\u043b\u044c ---</option>';
    if (d.models && d.models.length) {
      for (var m of d.models) {
        var o = document.createElement('option');
        o.value = m.id;
        o.textContent = (m.free ? '\ud83c\udd93 ' : '') + m.name;
        if (m.id === d.current) o.selected = true;
        sel.appendChild(o);
      }
      $('model-status-load').textContent = '\u2705 ' + d.models.length;
    } else {
      $('model-status-load').textContent = '\u274c ' + (d.error || '\u043d\u0435\u0442 \u043c\u043e\u0434\u0435\u043b\u0435\u0439');
    }
  } catch(e) {
    $('model-status-load').textContent = '\u274c ' + e.message;
  }
}

async function saveKey() {
  var p = $('provider-select').value;
  var k = $('api-key-input').value;
  if (!k) { $('key-status').textContent = '\u274c \u0412\u0432\u0435\u0434\u0438 \u043a\u043b\u044e\u0447'; return; }
  try {
    var old = await (await fetch('/api/settings')).json();
    var keys = old.api_keys || {};
    keys[p.toUpperCase()] = k;
    var r = await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ provider: p, api_keys: keys }) });
    var d = await r.json();
    if (d.status === 'saved') {
      $('key-status').textContent = '\u2705 \u041a\u043b\u044e\u0447 \u0441\u043e\u0445\u0440\u0430\u043d\u0451\u043d';
      toggleModelSection(true);
      loadModels();
    } else { $('key-status').textContent = '\u274c Error'; }
  } catch(e) { $('key-status').textContent = '\u274c ' + e.message; }
}

async function saveModel() {
  var m = $('model-select').value;
  var p = $('provider-select').value;
  if (!m) { $('model-status').textContent = '\u274c \u0412\u044b\u0431\u0435\u0440\u0438 \u043c\u043e\u0434\u0435\u043b\u044c'; return; }
  try {
    var r = await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: m, provider: p }) });
    var d = await r.json();
    $('model-status').textContent = d.status === 'saved' ? '\u2705 \u041c\u043e\u0434\u0435\u043b\u044c \u0438 \u043f\u0440\u043e\u0432\u0430\u0439\u0434\u0435\u0440 \u0441\u043e\u0445\u0440\u0430\u043d\u0435\u043d\u044b' : '\u274c Error';
  } catch(e) { $('model-status').textContent = '\u274c ' + e.message; }
}

try { loadSettings() } catch(e) {}