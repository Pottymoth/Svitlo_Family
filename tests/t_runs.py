from lib import *
print("== робота бота (повний цикл)")
A = st(("10:00", "12:00")); B = st(("14:00", "16:00"))

# R1 людина з двома групами: перше повідомлення пішло, друге ні -> вдруге надішлеться лише друге
e = Env(); e.subs({"200": ["4.1", "3.2"]}); e.set_page({"4.1": A, "3.2": B})
def boom(chat, text):
    if "3.2" in text: raise OSError("мережа")
e.send_hook = boom
s = e.run(); check("R1 перший запуск: надіслано 4.1", len(s) == 1 and "Група 4.1" in s[0][1], s)
e.send_hook = None; s = e.run()
check("R1 повтор лише 3.2", len(s) == 1 and "Група 3.2" in s[0][1], s)
s = e.run(); check("R1 далі тихо", s == [])

# R2 сьогодні пішло, завтра збій -> наступного разу лише завтра
e = Env(); e.subs({"200": "4.1"}); e.set_page({"4.1": A}, {"4.1": B})
e.send_hook = lambda c, t: (_ for _ in ()).throw(OSError("x")) if "Завтра" in t else None
s = e.run(); check("R2 сьогодні пішло", len(s) == 1 and "Сьогодні" in s[0][1])
e.send_hook = None; s = e.run(); check("R2 лише завтра", len(s) == 1 and "Завтра" in s[0][1], s)

# R3 людина заблокувала бота: видалено, адмін знає, решта отримала
e = Env(); e.subs({"200": "4.1", "300": "4.1", "100": "4.1"}); e.set_page({"4.1": A})
def forbid(chat, text):
    if chat == "200": raise urllib.error.HTTPError("u", 403, "Forbidden", {}, None)
e.send_hook = forbid; s = e.run()
d = bot.load_subs()
check("R3 видалено 200", "200" not in d["subs"] and "300" in d["subs"] and "100" in d["subs"], d["subs"].keys())
check("R3 адмін повідомлений", any("заблокував" in p.get("text", "") and p["chat_id"] == "100" for p in e.tg("sendMessage")), e.tg("sendMessage"))
check("R3 інші отримали", len(e.to(300)) == 1 and len(e.to(100)) == 1)
check("R3 стан 200 прибрано", bot.key_for("200") not in e.state())
e.send_hook = None; s = e.run(); check("R3 далі 200 не чіпаємо", e.to(200) == [])
# R3b заблокований у списку CHATS (не підписник): без падіння
e = Env(); os.environ["CHATS"] = "4.1=555, 4.1=666"; e.set_page({"4.1": A}); e.send_hook = lambda c, t: (_ for _ in ()).throw(urllib.error.HTTPError("u", 403, "F", {}, None)) if c == "555" else None
s = e.run(); check("R3b 666 отримав", len(e.to(666)) == 1)
# R3c 429: повторюємо наступного разу, не видаляємо
e = Env(); e.subs({"200": "4.1"}); e.set_page({"4.1": A}); e.send_hook = lambda c, t: (_ for _ in ()).throw(urllib.error.HTTPError("u", 429, "Too many", {}, None))
e.run(); check("R3c не видалено", "200" in bot.load_subs()["subs"]); e.send_hook = None; s = e.run(); check("R3c повтор надіслано", len(s) == 1)

# R4 завтрашній графік зник на мить і повернувся -> без дублів
e = Env(); e.subs({"200": "4.1"}); e.set_page({"4.1": A}, {"4.1": B}); e.run()
e.set_page({"4.1": A}); s = e.run(); check("R4 зник: тихо", s == [], s)
e.set_page({"4.1": A}, {"4.1": B}); s = e.run(); check("R4 повернувся: тихо", s == [], s)
e.set_page({"4.1": A}, {"4.1": st(("08:00", "09:00"))}); s = e.run(); check("R4 справжня зміна приходить", len(s) == 1 and "Завтра" in s[0][1])

# R5 минулі дні з'їдаються зі стану
e = Env(); e.subs({"200": "4.1"}); e.set_page({"4.1": A}, {"4.1": B}); e.run()
e.clock += timedelta(days=1); e.set_page({"4.1": B}); s = e.run()
k = bot.key_for("200"); days = list(e.state()[k])
check("R5 тільки актуальні дні", days == [e.day().isoformat()], days)
check("R5 новий день (колишнє завтра) без повтору", s == [], s)

# R6 лише службовий текст змінився: тихо, але стан оновлено
e = Env(); e.subs({"200": "4.1"}); e.set_page({"4.1": A}); e.run()
e.set_page({"4.1": A + " (оновлено)"}); s = e.run(); check("R6 тихо", s == [], s)
check("R6 стан оновлено", e.state()[bot.key_for("200")][e.day().isoformat()]["4.1"].endswith("(оновлено)"))

# R7 збої сайту: 2 спроби, лічильник, один сигнал адміну, відновлення
e = Env(); e.subs({"200": "4.1"}); e.set_page({"4.1": A}); e.run(); full0 = e.state()["_full"]
tries = []
bot.fetch = lambda: (_ for _ in ()).throw(OSError("site down"))
for n in range(1, 8):
    e.sent.clear(); e.calls.clear(); bot.main() if False else None
    st_ = e.state(); st_["_full"] = "2020-01-01T00:00:00+02:00"; json.dump(st_, open("state.json", "w")); e.calls.clear()
    bot.main()
    alert = [p for p in e.tg("sendMessage") if p["chat_id"] == "100"]
    check(f"R7 збій {n}: стан", e.state().get("_fails") == n and e.state()["_full"] == "2020-01-01T00:00:00+02:00")
    check(f"R7 збій {n}: сигнал лише на 5-му", bool(alert) == (n == 5), alert)
check("R7 людям нічого не пішло", e.sent == [])
e.page = {"rawHtml": e.set_page({"4.1": A}) or e.page["rawHtml"]} if False else e.page
e.set_page({"4.1": A})
bot.fetch = lambda: e.page
st_ = e.state(); json.dump(st_, open("state.json", "w")); e.calls.clear(); bot.main()
check("R7 відновлення: повідомлення адміну", any("знову відповідає" in p.get("text", "") for p in e.tg("sendMessage")))
check("R7 лічильник скинуто", "_fails" not in e.state())
e.calls.clear(); st_ = e.state(); st_["_full"] = "2020-01-01T00:00:00+02:00"; json.dump(st_, open("state.json", "w")); bot.main()
check("R7 без повторного сигналу", not any("знову відповідає" in p.get("text", "") for p in e.tg("sendMessage")))

# R7b fetch: рівно 2 спроби
import urllib.request
cnt = []
class Boom:
    def __enter__(s): raise OSError("x")
    def __exit__(s, *a): pass
orig = urllib.request.urlopen
urllib.request.urlopen = lambda *a, **k: (cnt.append(1), Boom())[1]
import importlib; importlib.reload(bot); bot.time.sleep = lambda s: None
try: bot.fetch()
except OSError: pass
urllib.request.urlopen = orig
check("R7b 2 спроби", len(cnt) == 2, cnt)
e = Env()  # повертає підроблені функції

# R8 сайт змінив формат (немає графіків): не червоний запуск, лічильник
e = Env(); e.subs({"200": "4.1"}); e.page = {"rawHtml": "<p>щось інше</p>"}; e.run()
check("R8", e.state().get("_fails") == 1 and e.sent == [])

# R9 швидкий запуск: нова людина отримує, старі не чіпаються, _full не змінюється
e = Env(); e.subs({"200": "4.1"}); e.set_page({"4.1": A}); e.run(); f0 = e.state()["_full"]
e.subs({"200": "4.1", "201": "4.1"}); e.sent.clear(); json.dump(e.state(), open("state.json", "w")); bot.main()
check("R9 лише нова людина", [c for c, _ in e.sent] == ["201"], e.sent); check("R9 _full лишився", e.state()["_full"] == f0)
e.sent.clear(); bot.main(); check("R9 далі нікого", e.sent == [])

# R10 тиха година
e = Env(hour=3); e.subs({"200": "4.1"}); e.set_page({"4.1": A}); s = e.run(); check("R10 ніч", s == [] and e.calls == [])
e.clock = e.clock.replace(hour=6); s = e.run(); check("R10 о 06:00 працює", len(s) == 1)

# R11 нова людина отримує сьогодні й завтра окремо
e = Env(); e.subs({"200": ["4.1", "3.2"]}); e.set_page({"4.1": A, "3.2": B}, {"4.1": B, "3.2": A}); s = e.run()
check("R11 4 повідомлення", len(s) == 4, len(s))
# R12 людина змінила групу: нова група дає перше повідомлення
e.subs({"200": "3.2"}); s = e.run(); check("R12 без дублів для старої групи", s == [], s)
e.subs({"200": ["3.2", "1.1"]}); e.set_page({"4.1": A, "3.2": B, "1.1": A}, {"4.1": B, "3.2": A, "1.1": B}); s = e.run()
check("R12 додана група: лише вона", len(s) == 2 and all("Група 1.1" in t for _, t in s), s)
# R13 група зникла з сайту
e.set_page({"3.2": B}, {"3.2": A}); s = e.run(); check("R13 тихо", s == [], s)
print("OK" if not fails else f"ПОМИЛКИ: {fails}")
sys.exit(1 if fails else 0)
