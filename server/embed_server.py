"""
Embedding Server (aiohttp) — port 9090
- POST /upload : upload file with profile + chunk settings
- GET  /search : search active profile
- GET  /profiles : list / switch / delete profiles
- GET  /compare : compare profiles
- GET  / : Web UI
"""
import sys, os, json, urllib.parse, asyncio, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from chunker import FixedSizeChunker, StructureChunker
from embedder import embed
from index_store import IndexStore, PROFILES_DIR, UPLOADS_DIR

# --- init ---
store = IndexStore()

# --- Web UI HTML ---
HTML = """<!DOCTYPE html>
<html lang="ru">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RAG Embedding Server</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,sans-serif;background:#f5f5f5;color:#333;padding:20px}
.tabs{display:flex;gap:4px;margin-bottom:20px;flex-wrap:wrap}
.tab{padding:10px 24px;border:none;background:#fff;border-radius:8px;cursor:pointer;font-size:15px;box-shadow:0 2px 8px rgba(0,0,0,.08)}
.tab.active{background:#007aff;color:#fff}
.panel{display:none}.panel.active{display:block}
.card{background:#fff;border-radius:12px;padding:24px;box-shadow:0 2px 8px rgba(0,0,0,.08);max-width:700px;margin:0 auto}
.card h2{margin-bottom:16px}
.card label{display:block;font-weight:600;margin-top:12px;margin-bottom:6px;font-size:14px}
.card input[type=file],.card input[type=text],.card input[type=number]{width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:8px;font-size:14px}
.card select{width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:8px;font-size:14px}
.card button{margin-top:16px;padding:10px 24px;background:#007aff;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:15px}
.card button.danger{background:#dc3545}
.card button.secondary{background:#6c757d}
.card .inline{display:flex;gap:12px}
.card .inline > div{flex:1}
.status{margin-top:12px;padding:10px;border-radius:8px;font-size:14px}
.status.ok{background:#d4edda;color:#155724}
.status.err{background:#f8d7da;color:#721c24}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.08)}
th,td{padding:10px 14px;text-align:left;border-bottom:1px solid #eee}
th{background:#fafafa;color:#666;font-size:13px}
tr:hover{background:#f8f9fa}
.result{margin-top:12px;background:#fff;border-radius:8px;padding:12px;box-shadow:0 1px 4px rgba(0,0,0,.1)}
.result .score{color:#007aff;font-weight:600;font-size:13px}
.result .src{color:#666;font-size:12px}
.result .text{margin-top:6px;line-height:1.5;font-size:14px}
.loading{text-align:center;padding:20px;color:#999}
.check-wrap{display:flex;gap:20px;margin-top:8px}
.check-wrap label{font-weight:400!important;margin:0!important}
</style>
</head>
<body>
<div class="tabs">
  <button class="tab active" onclick="switchTab('upload')">Upload</button>
  <button class="tab" onclick="switchTab('search')">Search</button>
  <button class="tab" onclick="switchTab('profile')">Profile</button>
  <button class="tab" onclick="switchTab('compare')">Compare</button>
  <button class="tab" onclick="switchTab('files')">Files</button>
</div>

<div id="panel-upload" class="panel active">
  <div class="card">
    <h2>Upload</h2>
    <label>Profile name:</label>
    <input type="text" id="profile-name" value="default" placeholder="default">
    <div class="inline">
      <div><label>Chunk size (words):</label><input type="number" id="chunk-size" value="512" min="64" step="64"></div>
      <div><label>Overlap:</label><input type="number" id="chunk-overlap" value="50" min="0" step="10"></div>
    </div>
    <div class="check-wrap">
      <label><input type="checkbox" id="use-fixed" checked> Fixed-size</label>
      <label><input type="checkbox" id="use-struct" checked> Structure</label>
    </div>
    <hr style="margin:16px 0;border:none;border-top:1px solid #eee">
    <label>One file (PDF, TXT, MD):</label>
    <input type="file" id="file-input" accept=".pdf,.txt,.md,.markdown">
    <button onclick="uploadFile()">Upload file</button>
    <hr style="margin:16px 0;border:none;border-top:1px solid #eee">
    <label>Whole folder (all .pdf/.txt/.md):</label>
    <input type="file" id="folder-input" webkitdirectory multiple>
    <button onclick="uploadFolder()">Upload folder</button>
    <div id="upload-status"></div>
  </div>
</div>

<div id="panel-search" class="panel">
  <div class="card">
    <h2>Search</h2>
    <label>Query:</label>
    <input type="text" id="search-input" placeholder="Enter search text..." onkeydown="if(event.key=='Enter')searchIndex()">
    <label>Strategy:</label>
    <select id="search-strategy">
      <option value="fixed_size">Fixed-size</option>
      <option value="structure">Structure-based</option>
    </select>
    <button onclick="searchIndex()">Search</button>
    <div id="search-results"></div>
  </div>
</div>

<div id="panel-profile" class="panel">
  <div class="card">
    <h2>Active profile</h2>
    <div id="profile-info"></div>
    <label>Switch to:</label>
    <select id="profile-switch" onchange="switchProfile()"><option>loading...</option></select>
    <br>
    <button class="danger" onclick="deleteProfile()">Delete active profile</button>
    <div id="profile-status"></div>
  </div>
</div>

<div id="panel-compare" class="panel">
  <div class="card">
    <h2>Compare profiles</h2>
    <button onclick="loadCompare()">Refresh</button>
    <div id="compare-results"></div>
  </div>
</div>

<div id="panel-files" class="panel">
  <div class="card">
    <h2>Files</h2>
    <button onclick="loadFiles()">Refresh</button>
    <div id="files-list"></div>
  </div>
</div>

<script>
function switchTab(t){
  document.querySelectorAll('.panel').forEach(e=>e.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(e=>e.classList.remove('active'));
  document.getElementById('panel-'+t).classList.add('active');
  event.target.classList.add('active');
}

async function uploadFile(){
  var f=document.getElementById('file-input').files[0];
  if(!f){showStatus('upload-status','Select a file','err');return}
  await doUpload(f,false);
}

async function uploadFolder(){
  var files=document.getElementById('folder-input').files;
  if(!files.length){showStatus('upload-status','Select a folder','err');return}
  showStatus('upload-status','Scanning...','ok');
  var ok=0,err=0,skip=0,todo=0;
  var errs='';
  var startTime=Date.now();
  // count only files that will be processed
  for(var i=0;i<files.length;i++){
    var ext=files[i].name.split('.').pop().toLowerCase();
    if(files[i].size>0&&['pdf','txt','md','markdown'].includes(ext)){todo++}
  }
  for(var i=0;i<files.length;i++){
    var f=files[i];
    var ext=f.name.split('.').pop().toLowerCase();
    if(f.size===0||!['pdf','txt','md','markdown'].includes(ext)){skip++;continue}
    var elapsed=Math.floor((Date.now()-startTime)/1000);
    var done=ok+err;
    var eta=done>0?' ETA:'+Math.floor(elapsed/done*(todo-done))+'s':' ETA:?';
    showStatus('upload-status',f.name+' ('+done+'/'+todo+') '+elapsed+'s'+eta,'ok');
    var fd=new FormData();
    fd.append('file',f);
    fd.append('profile',document.getElementById('profile-name').value.trim()||'default');
    fd.append('chunk_size',document.getElementById('chunk-size').value);
    fd.append('overlap',document.getElementById('chunk-overlap').value);
    fd.append('use_fixed',document.getElementById('use-fixed').checked?'1':'0');
    fd.append('use_struct',document.getElementById('use-struct').checked?'1':'0');
    try{
      var r=await fetch('/upload',{method:'POST',body:fd});
      var d=await r.json();
      if(d.status==='ok'){ok++}else{err++;errs+=f.name+': '+d.error+' | '}
    }catch(e){err++;errs+=f.name+': '+e.message+' | '}
  }
  var totalTime=Math.floor((Date.now()-startTime)/1000);
  var m=Math.floor(totalTime/60);
  var s=totalTime%60;
  showStatus('upload-status','OK:'+ok+' ERR:'+err+' SKIP:'+skip+' Time:'+m+'m'+s+'s'+(errs?'<br><small>'+errs+'</small>':''),ok?'ok':'err');
}

async function doUpload(f,silent){
  var fd=new FormData();
  fd.append('file',f);
  fd.append('profile',document.getElementById('profile-name').value.trim()||'default');
  fd.append('chunk_size',document.getElementById('chunk-size').value);
  fd.append('overlap',document.getElementById('chunk-overlap').value);
  fd.append('use_fixed',document.getElementById('use-fixed').checked?'1':'0');
  fd.append('use_struct',document.getElementById('use-struct').checked?'1':'0');
  try{
    var r=await fetch('/upload',{method:'POST',body:fd});
    var d=await r.json();
    if(d.status!=='ok'){if(!silent)showStatus('upload-status','Error: '+d.error,'err');return false}
    if(!silent)showStatus('upload-status','Ok: '+d.filename+' fixed:'+d.total_chunks.fixed_size+' struct:'+d.total_chunks.structure,'ok');
    return true;
  }catch(e){if(!silent)showStatus('upload-status','Error: '+e.message,'err');return false}
}

async function searchIndex(){
  var q=document.getElementById('search-input').value.trim();
  if(!q){document.getElementById('search-results').innerHTML='<div class="status err">Enter query</div>';return}
  var s=document.getElementById('search-strategy').value;
  document.getElementById('search-results').innerHTML='<div class="loading">Searching...</div>';
  try{
    var r=await fetch('/search?q='+encodeURIComponent(q)+'&strategy='+s+'&top_k=5');
    var d=await r.json();
    var h='';
    if(d.results&&d.results.length){
      h='<div style="margin-bottom:8px;color:#666">Profile: '+d.profile+' | Found: '+d.results.length+'</div>';
      for(var c of d.results){
        h+='<div class="result">'
          +'<span class="score">Score: '+c.score.toFixed(4)+'</span>'
          +' <span class="src">['+c.source+'] '+(c.section||'')+'</span>'
          +'<div class="text">'+escapeHtml(c.text.substring(0,500))+'</div>'
          +'</div>';
      }
    } else {
      h='<div class="status ok">Nothing found</div>';
    }
    document.getElementById('search-results').innerHTML=h;
  }catch(e){document.getElementById('search-results').innerHTML='<div class="status err">'+e.message+'</div>'}
}

async function loadCompare(){
  document.getElementById('compare-results').innerHTML='<div class="loading">Loading...</div>';
  try{
    var r=await fetch('/compare');var d=await r.json();
    var h='';
    if(d.profiles&&d.profiles.length){
      h='<table><tr><th>Profile</th><th>Files</th><th>Fixed chunks</th><th>Struct chunks</th></tr>';
      for(var p of d.profiles){
        h+='<tr><td>'+p.name+'</td><td>'+p.files+'</td><td>'+p.fixed+'</td><td>'+p.struct+'</td></tr>';
      }
      h+='</table>';
    } else {
      h='<div class="status ok">No profiles</div>';
    }
    document.getElementById('compare-results').innerHTML=h;
  }catch(e){document.getElementById('compare-results').innerHTML='<div class="status err">'+e.message+'</div>'}
}

async function loadFiles(){
  document.getElementById('files-list').innerHTML='<div class="loading">Loading...</div>';
  try{
    var r=await fetch('/files');var d=await r.json();
    var h='';
    if(d.files&&d.files.length){
      h='<table><tr><th>File</th><th>Date</th><th>Size</th><th>Fixed</th><th>Struct</th></tr>';
      for(var f of d.files){
        h+='<tr><td>'+escapeHtml(f.filename)+'</td><td>'+f.date+'</td><td>'+f.size+'</td><td>'+f.chunks_fixed+'</td><td>'+f.chunks_struct+'</td></tr>';
      }
      h+='</table>';
    } else {h='<div class="status ok">No files</div>';}
    document.getElementById('files-list').innerHTML=h;
  }catch(e){document.getElementById('files-list').innerHTML='<div class="status err">'+e.message+'</div>'}
}

async function loadProfileInfo(){
  var r=await fetch('/stats');var d=await r.json();
  document.getElementById('profile-info').innerHTML='<b>Active: '+d.profile+'</b> | Files: '+d.total_files+' | Fixed chunks: '+d.fixed_size.total_chunks+' | Struct chunks: '+d.structure.total_chunks;
}
async function loadProfileList(){
  var r=await fetch('/profiles');var d=await r.json();
  var sel=document.getElementById('profile-switch');
  sel.innerHTML='';
  for(var p of d.profiles){
    var o=document.createElement('option');
    o.value=p;o.text=p;
    if(p===d.active)o.selected=true;
    sel.appendChild(o);
  }
}
async function switchProfile(){
  var name=document.getElementById('profile-switch').value;
  try{
    var r=await fetch('/profile/switch?name='+encodeURIComponent(name),{method:'POST'});
    var d=await r.json();
    if(d.status==='ok'){
      loadProfileInfo();loadProfileList();
      document.getElementById('profile-status').innerHTML='<div class="status ok">Switched to: '+name+'</div>';
    }
  }catch(e){}
}
async function deleteProfile(){
  if(!confirm('Delete active profile? All index data will be lost.'))return;
  try{
    var r=await fetch('/profile/delete?name='+encodeURIComponent(document.getElementById('profile-switch').value),{method:'POST'});
    var d=await r.json();
    if(d.status==='ok'){
      loadProfileInfo();loadProfileList();
      document.getElementById('profile-status').innerHTML='<div class="status ok">Deleted</div>';
    }else{
      document.getElementById('profile-status').innerHTML='<div class="status err">'+d.error+'</div>';
    }
  }catch(e){}
}

loadProfileInfo();loadProfileList();

function showStatus(id,msg,cls){
  document.getElementById(id).innerHTML='<div class="status '+cls+'">'+msg+'</div>';
}
function escapeHtml(s){return s.replace(/&/g,'&').replace(/</g,'<').replace(/>/g,'>').replace(/"/g,'"')}
</script>
</body></html>"""


# --- HTTP helpers ---
async def send_json(writer, data, status=200):
    body = json.dumps(data, ensure_ascii=False)
    body_bytes = body.encode("utf-8")
    status_text = {200: "OK", 400: "Bad Request", 404: "Not Found", 500: "Internal Server Error"}
    resp = f"HTTP/1.1 {status} {status_text.get(status, 'Unknown')}\r\nContent-Type: application/json\r\nContent-Length: {len(body_bytes)}\r\nAccess-Control-Allow-Origin: *\r\n\r\n"
    writer.write(resp.encode("utf-8") + body_bytes)
    await writer.drain()

async def send_html(writer, html):
    body_bytes = html.encode("utf-8")
    resp = f"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(body_bytes)}\r\n\r\n"
    writer.write(resp.encode("utf-8") + body_bytes)
    await writer.drain()


# --- multipart parser ---
def parse_multipart(body, boundary):
    bound_bytes = boundary.encode("utf-8")
    delimiter = b"\r\n--" + bound_bytes
    parts = body.split(delimiter)
    result = []
    for part in parts:
        if part.strip() == b"--" or part.strip() == b"":
            continue
        hdr_end = part.find(b"\r\n\r\n")
        if hdr_end == -1:
            continue
        hdr = part[:hdr_end].decode("utf-8", errors="replace")
        data = part[hdr_end + 4:]
        if data.endswith(b"\r\n"):
            data = data[:-2]
        filename = ""
        field_name = ""
        for line in hdr.split("\r\n"):
            if line.lower().startswith("content-disposition"):
                for seg in line.split(";"):
                    seg = seg.strip()
                    if seg.startswith("name="):
                        field_name = seg.split("=", 1)[1].strip('"')
                    if seg.startswith("filename="):
                        filename = seg.split("=", 1)[1].strip('"')
        result.append((field_name, filename, data))
    return result


# --- text extraction ---
def extract_text_from_bytes(data, filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".pdf":
        try:
            import fitz
            doc = fitz.open(stream=data, filetype="pdf")
            pages = []
            for page in doc:
                pages.append(page.get_text())
            return "\f".join(pages), ext
        except Exception as e:
            return f"[PDF error: {e}]", ext
    else:
        return data.decode("utf-8", errors="replace"), ext


# --- HTTP router ---
async def handle_http(reader, writer):
    try:
        raw = await reader.readuntil(b"\r\n\r\n")
        lines = raw.decode("utf-8", errors="replace").split("\r\n")
        parts = lines[0].split(" ") if lines else [""]
        if len(parts) < 2:
            await send_json(writer, {"error": "Bad Request"}, 400)
            return
        method = parts[0]
        path = parts[1].split("?")[0]
        qp = {}
        if "?" in parts[1]:
            for p in parts[1].split("?", 1)[1].split("&"):
                if "=" in p:
                    k, v = p.split("=", 1)
                    qp[urllib.parse.unquote(k)] = urllib.parse.unquote(v)
        headers = {}
        for l in lines[1:]:
            if ": " in l:
                k, v = l.split(": ", 1)
                headers[k.lower()] = v
        content_type = headers.get("content-type", "")
        cl = int(headers.get("content-length", 0))
        body = b""
        if cl > 0:
            body = await reader.readexactly(cl)

        # --- GET / ---
        if method == "GET" and path == "/":
            await send_html(writer, HTML)

        # --- GET /stats ---
        elif method == "GET" and path == "/stats":
            await send_json(writer, store.get_stats())

        # --- GET /profiles ---
        elif method == "GET" and path == "/profiles":
            profiles = store.list_profiles()
            await send_json(writer, {
                "profiles": profiles,
                "active": store.get_active_name(),
            })

        # --- POST /profile/switch ---
        elif method == "POST" and path == "/profile/switch":
            name = qp.get("name", "default")
            store.load_profile(name)
            await send_json(writer, {"status": "ok", "profile": name})

        # --- POST /profile/delete ---
        elif method == "POST" and path == "/profile/delete":
            name = qp.get("name", "")
            if not name or name == store.get_active_name():
                await send_json(writer, {"status": "error", "error": "Cannot delete active profile"}, 400)
                return
            ok = store.delete_profile(name)
            if ok:
                await send_json(writer, {"status": "ok"})
            else:
                await send_json(writer, {"status": "error", "error": "Delete failed"}, 500)

        # --- GET /files ---
        elif method == "GET" and path == "/files":
            await send_json(writer, {"files": store.get_files_list()})

        # --- GET /compare ---
        elif method == "GET" and path == "/compare":
            all_profiles = store.list_profiles()
            profile_data = []
            for name in all_profiles:
                # load each profile temporarily for stats
                from index_store import ProfileIndex
                p = ProfileIndex(name)
                s = p.get_stats()
                profile_data.append({
                    "name": name,
                    "files": s["total_files"],
                    "fixed": s["fixed_size"]["total_chunks"],
                    "struct": s["structure"]["total_chunks"],
                })
            await send_json(writer, {"profiles": profile_data})

        # --- GET /search ---
        elif method == "GET" and path == "/search":
            query = qp.get("q", "").strip()
            strategy = qp.get("strategy", "fixed_size")
            top_k = int(qp.get("top_k", 5))
            if not query:
                await send_json(writer, {"error": "Empty query"}, 400)
                return
            try:
                q_emb = embed([query])
                if not q_emb:
                    await send_json(writer, {"results": []})
                    return
                results = store.search(q_emb[0], strategy, top_k)
                await send_json(writer, {
                    "query": query,
                    "strategy": strategy,
                    "profile": store.get_active_name(),
                    "results": results,
                })
            except Exception as e:
                await send_json(writer, {"error": str(e)}, 500)

        # --- POST /upload ---
        elif method == "POST" and path == "/upload":
            boundary = ""
            if "boundary=" in content_type:
                boundary = content_type.split("boundary=", 1)[1].strip()
            if not boundary:
                await send_json(writer, {"status": "error", "error": "No boundary"}, 400)
                return
            parsed = parse_multipart(body, boundary)

            # extract params
            params = {"profile": "default", "chunk_size": "512", "overlap": "50",
                      "use_fixed": "1", "use_struct": "1"}
            file_data = None
            filename = ""
            for field_name, fn, data in parsed:
                if fn and data:
                    filename = fn
                    file_data = data
                elif field_name in params:
                    params[field_name] = data.decode("utf-8", errors="replace")
            if not filename or file_data is None:
                await send_json(writer, {"status": "error", "error": "No file"}, 400)
                return

            profile_name = params["profile"]
            chunk_size = int(params["chunk_size"])
            overlap = int(params["overlap"])
            use_fixed = params["use_fixed"] == "1"
            use_struct = params["use_struct"] == "1"

            # sanitize filename: remove path separators from nested folders
            safe_filename = filename.replace("/", "_").replace("\\", "_")

            # switch to profile
            store.load_profile(profile_name)

            # save file copy
            upload_path = os.path.join(UPLOADS_DIR, safe_filename)
            with open(upload_path, "wb") as f:
                f.write(file_data)

            # extract text
            text, ext = extract_text_from_bytes(file_data, filename)

            total_fixed = 0
            total_struct = 0

            # fixed-size chunks
            if use_fixed:
                fixed_chunker = FixedSizeChunker(chunk_size=chunk_size, overlap=overlap)
                fixed_chunks = fixed_chunker.chunk(text, source=filename)
                # add chunk_size/overlap to metadata
                for c in fixed_chunks:
                    c["chunk_size"] = chunk_size
                    c["overlap"] = overlap
                fixed_texts = [c["text"] for c in fixed_chunks]
                if fixed_texts:
                    try:
                        fixed_embs = embed(fixed_texts)
                        store.add_embeddings(fixed_chunks, fixed_embs, "fixed_size")
                        total_fixed = len(fixed_chunks)
                    except Exception as e:
                        await send_json(writer, {"status": "error", "error": f"Fixed embed error: {e}"}, 500)
                        return

            # structure chunks
            if use_struct:
                struct_chunker = StructureChunker()
                struct_chunks = struct_chunker.chunk(text, source=filename, file_ext=ext)
                for c in struct_chunks:
                    c["chunk_size"] = chunk_size
                    c["overlap"] = overlap
                struct_texts = [c["text"] for c in struct_chunks]
                if struct_texts:
                    try:
                        struct_embs = embed(struct_texts)
                        store.add_embeddings(struct_chunks, struct_embs, "structure")
                        total_struct = len(struct_chunks)
                    except Exception as e:
                        await send_json(writer, {"status": "error", "error": f"Struct embed error: {e}"}, 500)
                        return

            # register + save
            store.register_file(filename, len(file_data), total_fixed, total_struct)
            store.save()

            await send_json(writer, {
                "status": "ok",
                "filename": filename,
                "profile": profile_name,
                "total_chunks": {"fixed_size": total_fixed, "structure": total_struct},
                "chunk_size": chunk_size,
                "overlap": overlap,
            })

        else:
            await send_json(writer, {"error": "Not Found"}, 404)

    except Exception as e:
        try:
            await send_json(writer, {"error": str(e)}, 500)
        except:
            pass
    finally:
        try:
            writer.close()
        except:
            pass


async def main():
    host, port = "0.0.0.0", 9090
    print("=" * 55)
    print("   [RAG] Embedding Server started!")
    print(f"   http://localhost:{port}")
    print("=" * 55)
    print("   Ollama: nomic-embed-text")
    print("   Default profile: 512/50")
    print("=" * 55)

    server = await asyncio.start_server(handle_http, host, port)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())