# Shared HTML parts for Chat Server
# Kept clean of RAG logic for Firefox compatibility

SETTINGS_PANEL = """
<div id="panel-settings" class="panel">
  <div class="card">
    <h2>\u2699\ufe0f \u041d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0438</h2>

    <label>\u041f\u0440\u043e\u0432\u0430\u0439\u0434\u0435\u0440</label>
    <select id="provider-select" onchange="onProviderChange()">
      <option value="deepseek">DeepSeek</option>
      <option value="openrouter">OpenRouter</option>
    </select>

    <label style="margin-top:16px">API \u043a\u043b\u044e\u0447</label>
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
      <input type="password" id="api-key-input" placeholder="sk-..." style="flex:1">
      <button onclick="saveKey()" style="white-space:nowrap;margin:0">\ud83d\udcbe \u0421\u043e\u0445\u0440\u0430\u043d\u0438\u0442\u044c \u043a\u043b\u044e\u0447</button>
    </div>
    <div id="key-status" style="font-size:14px;margin-top:4px"></div>

    <div id="model-section" style="display:none;margin-top:16px">
      <label>\u041c\u043e\u0434\u0435\u043b\u044c</label>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
        <label style="font-weight:400;margin:0;white-space:nowrap;display:flex;align-items:center;gap:4px">
          <input type="checkbox" id="show-free" checked> \ud83c\udd93 \u0422\u043e\u043b\u044c\u043a\u043e \u0431\u0435\u0441\u043f\u043b\u0430\u0442\u043d\u044b\u0435
        </label>
        <button onclick="loadModels()" style="white-space:nowrap;margin:0">\ud83d\udd04 \u0417\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c \u043c\u043e\u0434\u0435\u043b\u0438</button>
      </div>
      <select id="model-select" style="margin-bottom:6px">
        <option value="">--- \u0432\u044b\u0431\u0435\u0440\u0438 \u043c\u043e\u0434\u0435\u043b\u044c ---</option>
      </select>
      <div id="model-status-load" style="font-size:13px;margin-top:2px"></div>
      <button onclick="saveModel()" style="margin-top:8px">\ud83d\udcbe \u0421\u043e\u0445\u0440\u0430\u043d\u0438\u0442\u044c \u043c\u043e\u0434\u0435\u043b\u044c</button>
      <div id="model-status" style="font-size:14px;margin-top:4px"></div>
    </div>
  </div>
</div>
"""