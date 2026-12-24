# Providers gate: key check, automatic model choice, tool-call probe fallback, Arabic errors,
# provider-specific headers — against a local fake OpenAI-compatible server (offline).
import sys, re, json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT = Path(__file__).resolve().parents[1].as_posix()
TEMP = TemporaryDirectory()
SCRATCH = Path(TEMP.name).as_posix()
sys.path.insert(0, ROOT + '/core')
from forge import providers as P
from forge.agents import OpenAICompatClient

checks = []
def check(name, ok): checks.append((name, bool(ok)))

STATE = {"models": [], "no_tools": set(), "fail": {}, "seen": []}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def _auth(self):
        STATE["seen"].append(dict(self.headers))
        if self.headers.get("Authorization") != "Bearer good-key":
            self._send(401, {"error": {"message": "Invalid API Key"}}); return False
        return True
    def do_GET(self):
        if not self._auth(): return
        self._send(200, {"object": "list", "data": STATE["models"]})
    def do_POST(self):
        if not self._auth(): return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        m = body["model"]
        if m in STATE["fail"]:
            self._send(STATE["fail"][m], {"error": {"message": f"model {m} unavailable"}}); return
        if "tools" in body and body["tools"] is None:
            self._send(400, {"error": {"message": "tools must not be null"}}); return
        msg = {"role": "assistant", "content": "ok"}
        if body.get("tools") and m not in STATE["no_tools"]:
            msg = {"role": "assistant", "content": None, "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "ping", "arguments": "{\"ok\": true}"}}]}
        self._send(200, {"choices": [{"message": msg}]})

srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}/v1"

# --- catalog preferences (parsed from the TS catalog) rank real-looking model lists ---
ts = open(ROOT + '/app/docforge/src/providers.ts', encoding='utf-8').read()
prefs = {}
for m in re.finditer(r'id: "(\w+)".*?prefer: \[(.*?)\],', ts, re.S):
    prefs[m.group(1)] = [json.loads(x) for x in re.findall(r'"(?:[^"\\]|\\.)*"', m.group(2))]
order = list(prefs)
check("catalog has 12 providers incl. 6 free to start", len(prefs) == 12 and len(re.findall(r'tier: "free",', ts)) == 6)
check("order: Groq default, DeepSeek 2nd, Qwen 3rd, local/custom last",
      order[:3] == ["groq", "deepseek", "qwen"] and order[-2:] == ["ollama", "custom"])
check("default settings provider is Groq", '{ id: "groq"' in open(ROOT + '/app/docforge/src/settings.ts', encoding='utf-8').read())
for pid in ("groq", "deepseek", "qwen", "gemini", "openrouter", "cerebras", "mistral", "openai", "anthropic"):
    check(f"{pid}: key page link present", re.search(rf'id: "{pid}".*?keyUrl: "https://', ts, re.S) is not None)
ids = lambda *xs: [{"id": x} for x in xs]
R = lambda pid, models: P.rank(models, prefs[pid])[0]
check("groq picks gpt-oss-120b over whisper/guard/8b",
      R("groq", ids("whisper-large-v3", "meta-llama/llama-guard-4-12b", "llama-3.1-8b-instant", "openai/gpt-oss-120b", "llama-3.3-70b-versatile")) == "openai/gpt-oss-120b")
check("groq falls back to llama-3.3-70b", R("groq", ids("whisper-large-v3", "llama-3.3-70b-versatile", "llama-3.1-8b-instant")) == "llama-3.3-70b-versatile")
check("gemini picks newest plain flash (strips models/ prefix upstream)",
      R("gemini", ids("gemini-2.5-flash", "gemini-3.1-flash", "gemini-3.1-flash-lite", "gemini-3.1-pro", "text-embedding-004", "imagen-4")) == "gemini-3.1-flash")
check("openrouter prefers the free router, then :free",
      R("openrouter", ids("openai/gpt-5", "meta-llama/llama-3.3-70b-instruct:free", "openrouter/free")) == "openrouter/free")
check("openrouter skips free models without tool support",
      P.rank([{"id": "a/x:free", "tools": False}, {"id": "b/y:free", "tools": True}], prefs["openrouter"])[0] == "b/y:free")
check("openai picks newest gpt-5 mini", R("openai", ids("gpt-4o-mini", "gpt-5-mini", "gpt-5.2-mini", "gpt-5.2", "dall-e-3", "tts-1")) == "gpt-5.2-mini")
check("anthropic picks newest sonnet",
      R("anthropic", ids("claude-haiku-4-5-20251001", "claude-sonnet-4-5-20250929", "claude-sonnet-5-5", "claude-opus-5-5")) == "claude-sonnet-5-5")
check("qwen picks qwen-plus, never vision/translation/omni",
      R("qwen", ids("qwen-vl-max", "qwen-mt-plus", "qwen3-omni-flash", "qwen-plus", "qwen-max")) == "qwen-plus")
check("qwen falls back to newest qwen3 text model", R("qwen", ids("qwen-vl-plus", "qwen3-8b", "qwen3-32b")) in ("qwen3-32b", "qwen3-8b"))
check("deepseek picks deepseek-chat", R("deepseek", ids("deepseek-reasoner", "deepseek-chat")) == "deepseek-chat")
check("mistral picks medium-latest", R("mistral", ids("mistral-embed", "mistral-small-latest", "mistral-medium-latest", "codestral-latest")) == "mistral-medium-latest")

# --- check(): key errors in Arabic ---
STATE["models"] = ids("llama-3.3-70b-versatile", "openai/gpt-oss-120b", "whisper-large-v3")
bad = P.check(BASE, "wrong", prefs["groq"])
check("wrong key -> Arabic 'المفتاح غير صحيح' + provider message", not bad["ok"] and "المفتاح غير صحيح" in bad["error"] and "Invalid API Key" in bad["error"])
off = P.check("http://127.0.0.1:9/v1", "good-key", [])
check("unreachable local server -> Ollama hint", not off["ok"] and "Ollama" in off["error"])
check("bad URL refused", not P.check("ftp://x", "k")["ok"])

# --- check(): happy path picks preferred model, verified by a tool probe ---
ok = P.check(BASE, "good-key", prefs["groq"])
check("good key -> preferred model chosen with tools", ok["ok"] and ok["model"] == "openai/gpt-oss-120b" and ok["tools"])
check("non-chat models filtered from list", "whisper-large-v3" not in ok["models"])

# --- probe fallback: best model rate-limited/without tools -> next one ---
STATE["no_tools"] = {"openai/gpt-oss-120b"}
fb = P.check(BASE, "good-key", prefs["groq"])
check("model without tool calls is skipped", fb["ok"] and fb["model"] == "llama-3.3-70b-versatile" and fb["tools"])
STATE["no_tools"] = set(); STATE["fail"] = {"openai/gpt-oss-120b": 404}
check("unavailable model is skipped", P.check(BASE, "good-key", prefs["groq"])["model"] == "llama-3.3-70b-versatile")
STATE["fail"] = {"openai/gpt-oss-120b": 429, "llama-3.3-70b-versatile": 429}
q = P.check(BASE, "good-key", prefs["groq"])
check("quota exhausted -> Arabic 'تجاوزت حد' and stops probing", not q["ok"] and "تجاوزت حد" in q["error"] and len(q["tried"]) == 1)
STATE["fail"] = {}; STATE["no_tools"] = {"openai/gpt-oss-120b", "llama-3.3-70b-versatile"}
w = P.check(BASE, "good-key", prefs["groq"])
check("no tool support anywhere -> ok with Arabic warning", w["ok"] and not w["tools"] and "الأدوات" in w["warning"])
STATE["no_tools"] = set()
check("manual model kept when still offered", P.check(BASE, "good-key", prefs["groq"], current="llama-3.3-70b-versatile")["model"] == "llama-3.3-70b-versatile")

# --- headers per provider ---
h = P.headers("https://api.anthropic.com/v1", "sk-ant-x")
check("anthropic gets x-api-key + version", h["x-api-key"] == "sk-ant-x" and "anthropic-version" in h)
check("openrouter gets attribution headers", "X-Title" in P.headers("https://openrouter.ai/api/v1", "k"))
check("no key (ollama) still sends a bearer", P.headers("http://localhost:11434/v1", "")["Authorization"] == "Bearer none")

# --- agent client: omits null tools, Arabic errors ---
c = OpenAICompatClient(BASE, "good-key", "llama-3.3-70b-versatile")
check("client chat without tools does not send tools: null", c.chat([{"role": "user", "content": "hi"}])["content"] == "ok")
try:
    OpenAICompatClient(BASE, "wrong", "x").chat([{"role": "user", "content": "hi"}]); err = ""
except RuntimeError as e:
    err = str(e)
check("client error is the Arabic explanation", "المفتاح غير صحيح" in err)

from unittest.mock import patch
import requests
client = OpenAICompatClient(BASE, "synthetic", "model")
with patch("forge.agents.requests.post", side_effect=requests.Timeout("simulated")), patch("forge.agents.time.sleep"):
    try:
        client.chat([])
        retry_ok = False
    except RuntimeError:
        retry_ok = client.calls == 3
check("timeout stops after bounded retries", retry_ok)
for key, value in (("calls", 24), ("tokens", 60000), ("started", client.started-301)):
    c = OpenAICompatClient(BASE, "synthetic", "model")
    setattr(c, key, value)
    with patch("forge.agents.requests.post") as send:
        try:
            c.chat([])
            blocked = False
        except RuntimeError:
            blocked = not send.called
    check(f"job budget {key} blocks next call", blocked)
srv.shutdown()
for n, ok_ in checks: print(("PASS" if ok_ else "FAIL"), "-", n)
fails = [n for n, ok_ in checks if not ok_]
print("PROVIDERS GATE:", "PASSED" if not fails else f"FAILED {fails}")
sys.exit(0 if not fails else 1)
