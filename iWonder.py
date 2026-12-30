#!/usr/bin/env python3
"""iWonder four-provider AI gateway. Run: python iwonder_multi_ai.py
Open http://127.0.0.1:8765. API keys are RAM-only and cleared on restart.
Provider API usage may incur charges. Keep this server bound to localhost.
"""
import argparse, json, logging, threading, uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse

LOCK = threading.Lock()
KEYS, HISTORY = {}, []
PROVIDERS = {
 "openai": ("ChatGPT / OpenAI","https://api.openai.com/v1/responses","gpt-6.3-astra","responses"),
 "perplexity": ("Perplexity","https://api.perplexity.ai/chat/completions","sonar-pro","chat"),
 "claude": ("Claude / Anthropic","https://api.anthropic.com/v1/messages","claude-sonnet-4-6","claude"),
 "grok": ("Grok / xAI","https://api.x.ai/v1/chat/completions","grok-4","chat"),
}
HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>iWonder AI Gateway</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at top,#1b4164,#07111f 60%);color:#eef6ff;font:16px system-ui}
main{max-width:980px;margin:auto;padding:22px 16px 50px}h1{font-size:clamp(3rem,10vw,5rem);color:#ffc857;margin:0}
h2{font-size:1.2rem}.muted{color:#a9bbd0}.panel,.provider{background:#102037;border:1px solid #284968;border-radius:16px;padding:17px;margin-top:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}.provider{margin:0;background:#091727}
h3{color:#48caff;margin:0 0 8px}label{display:block;margin:10px 0 5px}input,select,textarea{width:100%;padding:11px;border:1px solid #355674;border-radius:9px;background:#071321;color:white;font:inherit}
textarea{min-height:100px}button{margin:10px 8px 0 0;padding:11px 16px;border:0;border-radius:10px;background:#087bb0;color:white;font-weight:700;font-size:1rem}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#071321;padding:14px;border-radius:10px;min-height:55px}
.pill{font-size:.78rem;color:#8df0c9}.err{color:#ffaaaa}
</style></head><body><main><div class="muted">UNIVERSAL INTELLIGENCE ORGANISM</div><h1>iWonder</h1>
<p class="muted">Four-provider AI gateway · Local server</p>
<section class="panel"><h2>Provider API connections</h2>
<p class="muted">Paste API keys from each provider's developer console. Keys stay in server memory only and are cleared when the server stops. Never share this local server publicly.</p>
<div class="grid" id="providers"></div><button id="save">Save keys in memory</button><button id="refresh">Refresh status</button><span id="msg" class="muted"></span></section>
<section class="panel"><h2>Ask the AI council</h2><label>Provider</label><select id="provider"><option value="openai">ChatGPT / OpenAI</option><option value="perplexity">Perplexity</option><option value="claude">Claude / Anthropic</option><option value="grok">Grok / xAI</option><option value="all">All four — compare</option></select>
<label>Model override (optional)</label><input id="model" placeholder="Use configured default model">
<label>Your question</label><textarea id="prompt" placeholder="Ask iWonder..."></textarea><button id="send">Send question</button><pre id="answers">Configure an API key to begin.</pre></section>
<section class="panel"><h2>Important</h2><p class="muted">API use is billed separately from consumer subscriptions. The OpenAI, Anthropic, Perplexity, and xAI API keys are separate credentials. iWonder forwards your prompt to the selected provider; it does not independently verify provider answers.</p></section>
</main><script>
const names={openai:"ChatGPT / OpenAI",perplexity:"Perplexity",claude:"Claude / Anthropic",grok:"Grok / xAI"};
const defaults={openai:"gpt-6.3-astra",perplexity:"sonar-pro",claude:"claude-sonnet-4-6",grok:"grok-4"};
const $=x=>document.getElementById(x);
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function api(url,opts={}){let r=await fetch(url,{headers:{'Content-Type':'application/json'},...opts}),d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d}
function draw(status={}){$('providers').innerHTML=Object.keys(names).map(k=>`<div class="provider"><h3>${names[k]}</h3><span class="pill">${status[k]?'● KEY SAVED':'○ NOT CONFIGURED'}</span><label>API key</label><input id="key_${k}" type="password" autocomplete="off" placeholder="Paste API key"><label>Model ID</label><input id="model_${k}" value="${defaults[k]}"></div>`).join('')}
async function refresh(){draw((await api('/api/status')).providers)}
async function save(){let keys={},models={};for(let k of Object.keys(names)){let v=$('key_'+k).value.trim();if(v)keys[k]=v;models[k]=$('model_'+k).value.trim()}let d=await api('/api/config',{method:'POST',body:JSON.stringify({keys,models})});$('msg').textContent=' Saved in RAM only.';Object.keys(names).forEach(k=>$('key_'+k).value='');await refresh()}
async function send(){let prompt=$('prompt').value.trim();if(!prompt)return $('answers').textContent='Enter a question.';$('send').disabled=true;$('answers').textContent='Contacting provider(s)...';try{let d=await api('/api/chat',{method:'POST',body:JSON.stringify({provider:$('provider').value,model:$('model').value.trim(),prompt})});$('answers').textContent=d.results.map(x=>'=== '+x.provider+' ('+(x.model||'')+') ===\n'+(x.text||x.error)).join('\n\n')}catch(e){$('answers').textContent='Error: '+e.message}finally{$('send').disabled=false}}
$('save').onclick=()=>save().catch(e=>$('msg').textContent=e.message);$('refresh').onclick=()=>refresh().catch(e=>$('msg').textContent=e.message);$('send').onclick=send;refresh().catch(e=>$('msg').textContent=e.message);
</script></body></html>"""

def request_json(url, headers, payload):
    req = Request(url, data=json.dumps(payload).encode(), headers={**headers,"Content-Type":"application/json"}, method="POST")
    try:
        with urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except HTTPError as e:
        detail=e.read().decode(errors="replace")
        try:
            x=json.loads(detail); detail=x.get("error",x)
            if isinstance(detail,dict): detail=detail.get("message",str(detail))
        except Exception: pass
        raise RuntimeError(f"HTTP {e.code}: {detail}")
    except URLError as e: raise RuntimeError(f"Network error: {e.reason}")

def provider_call(key, prompt, model_override=""):
    label,url,default,kind=PROVIDERS[key]; model=model_override or default
    if kind=="responses":
        payload={"model":model,"input":[{"role":"user","content":[{"type":"input_text","text":prompt}]}]}
        headers={"Authorization":"Bearer "+KEYS[key]}
    elif kind=="claude":
        payload={"model":model,"max_tokens":2048,"messages":[{"role":"user","content":prompt}]}
        headers={"x-api-key":KEYS[key],"anthropic-version":"2023-06-01"}
    else:
        payload={"model":model,"messages":[{"role":"user","content":prompt}]}
        headers={"Authorization":"Bearer "+KEYS[key]}
    data=request_json(url,headers,payload)
    if key=="openai":
        text=data.get("output_text","")
        if not text:
            text="\n".join(part.get("text","") for item in data.get("output",[]) for part in item.get("content",[]) if part.get("type")=="output_text")
    elif key=="claude":
        text="\n".join(part.get("text","") for part in data.get("content",[]) if part.get("type")=="text")
    else:
        content=data.get("choices",[{}])[0].get("message",{}).get("content","")
        text=content if isinstance(content,str) else json.dumps(content,ensure_ascii=False)
    return {"provider":label,"model":model,"text":text or json.dumps(data,ensure_ascii=False),"usage":data.get("usage")}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args): logging.info("%s - %s",self.address_string(),fmt%args)
    def send_json(self,status,obj):
        raw=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(raw)
    def body(self):
        n=int(self.headers.get("Content-Length","0"))
        if n<0 or n>128*1024: raise ValueError("Request too large")
        x=json.loads(self.rfile.read(n).decode() or "{}")
        if not isinstance(x,dict): raise ValueError("JSON object required")
        return x
    def do_GET(self):
        route=urlparse(self.path).path
        if route=="/":
            raw=HTML.encode();self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
        elif route=="/api/status":
            with LOCK: s={k:bool(KEYS.get(k)) for k in PROVIDERS}
            self.send_json(200,{"providers":s})
        elif route=="/api/health": self.send_json(200,{"status":"ok","version":"2.0.0"})
        elif route=="/api/history":
            with LOCK: h=list(HISTORY)
            self.send_json(200,{"history":h})
        else:self.send_json(404,{"error":"Not found"})
    def do_POST(self):
        try: data=self.body()
        except Exception as e:self.send_json(400,{"error":str(e)});return
        route=urlparse(self.path).path
        if route=="/api/config":
            keys=data.get("keys",{});models=data.get("models",{})
            if not isinstance(keys,dict) or not isinstance(models,dict):return self.send_json(400,{"error":"keys/models must be objects"})
            with LOCK:
                for k,v in keys.items():
                    if k in PROVIDERS and isinstance(v,str) and v.strip():KEYS[k]=v.strip()
                for k,v in models.items():
                    if k in PROVIDERS and isinstance(v,str) and v.strip():
                        label,url,_,kind=PROVIDERS[k];PROVIDERS[k]=(label,url,v.strip(),kind)
                s={k:bool(KEYS.get(k)) for k in PROVIDERS}
            self.send_json(200,{"providers":s,"message":"Saved in server memory only."})
        elif route=="/api/chat":
            prompt=str(data.get("prompt","")).strip();which=data.get("provider","")
            if not prompt:return self.send_json(400,{"error":"Prompt required"})
            selected=list(PROVIDERS) if which=="all" else [which]
            if any(k not in PROVIDERS for k in selected):return self.send_json(400,{"error":"Unknown provider"})
            override=str(data.get("model","")).strip();results=[]
            for k in selected:
                with LOCK: key=KEYS.get(k,"")
                if not key: results.append({"provider":PROVIDERS[k][0],"error":"API key not configured"});continue
                try: results.append(provider_call(k,prompt,override if which!="all" else ""))
                except Exception as e: results.append({"provider":PROVIDERS[k][0],"error":str(e)})
            with LOCK:
                HISTORY.append({"id":str(uuid.uuid4()),"time":datetime.now(timezone.utc).isoformat(),"provider":which,"prompt":prompt[:8000]})
                del HISTORY[:-100]
            self.send_json(200,{"results":results})
        else:self.send_json(404,{"error":"Not found"})

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--host",default="127.0.0.1");parser.add_argument("--port",type=int,default=8765)
    a=parser.parse_args();logging.basicConfig(level=logging.INFO)
    server=ThreadingHTTPServer((a.host,a.port),Handler)
    print(f"iWonder AI Gateway running at http://{a.host}:{a.port}")
    print("API keys remain in memory only. Ctrl+C stops the server.")
    try:server.serve_forever()
    except KeyboardInterrupt:print("Stopping iWonder.")
    finally:server.server_close()
if __name__=="__main__":main()
