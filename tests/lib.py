import sys, os, json, tempfile, io, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bot
from datetime import datetime as real, timedelta, date
from zoneinfo import ZoneInfo

NOW = real(2026, 12, 17, 12, 0, tzinfo=ZoneInfo("Europe/Kyiv"))
OK = "Електроенергія є."
def st(*t): return "Електроенергії немає " + ", ".join(f"з {a} до {b}" for a, b in t) + "."
fails = []
def check(name, cond, info=""):
    if not cond:
        fails.append(name); print("  ✗", name, info)

class Env:
    """Ізольоване середовище: тека, підроблені Telegram, сайт і час."""
    def __init__(self, hour=12, minute=0, day=17):
        self.dir = tempfile.mkdtemp(); os.chdir(self.dir)
        for k in ("CHAT_ID", "GROUPS", "CHATS"): os.environ.pop(k, None)
        os.environ.update(BOT_TOKEN="123:SECRET", ADMIN="100")
        self.sent, self.calls, self.page, self.send_hook, self.fetch_hook = [], [], None, None, None
        self.clock = real(2026, 12, day, hour, minute, tzinfo=ZoneInfo("Europe/Kyiv"))
        env = self
        class D(real):
            @classmethod
            def now(cls, tz=None): return env.clock if tz else env.clock.replace(tzinfo=None)
        bot.datetime = D
        bot.time.sleep = lambda s: None
        bot.draw = lambda *a, **k: b"PNG"
        def send(chat, text, picture=None):
            if self.send_hook: self.send_hook(chat, text)
            self.sent.append((str(chat), text))
        bot.send = send
        def call(method, **p):
            self.calls.append((method, p))
            return {"ok": True, "result": []}
        bot.call = call
        def fetch():
            if self.fetch_hook: self.fetch_hook()
            return self.page
        bot.fetch = fetch
    def day(self, n=0): return (self.clock + timedelta(days=n)).date()
    def set_page(self, today=None, tomorrow=None, **extra):
        items = []
        for n, m in ((0, today), (1, tomorrow)):
            if m is None: continue
            items.append({"rawHtml": f"<p>Графік погодинних відключень на {self.day(n):%d.%m.%Y}</p>" + "".join(f"<p>Група {g}. {s}</p>" for g, s in m.items())})
        self.page = {"hydra:member": [{"menuItems": items}]}
    def subs(self, mapping):
        bot.save_subs({"subs": {c: {"g": g, "n": f"Н{c}"} for c, g in mapping.items()}, "pending": {}, "denied": {}})
    def run(self, full=True):
        self.sent.clear(); self.calls.clear()
        st_ = self.state()
        if full: st_["_full"] = "2020-01-01T00:00:00+02:00"
        json.dump(st_, open("state.json", "w"))
        bot.main()
        return list(self.sent)
    def state(self):
        try: return json.load(open("state.json"))
        except FileNotFoundError: return {}
    def tg(self, method): return [p for m, p in self.calls if m == method]
    def to(self, chat): return [t for c, t in self.sent if c == str(chat)]
