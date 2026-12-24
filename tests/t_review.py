from lib import *
import http.client
print("== виправлення після рев'ю 24.12")
REAL_DRAW = bot.draw
T = date(2026, 12, 17); A = st(("14:00", "16:00"))
q = []; n = [0]
def say(u, t): n[0] += 1; return {"update_id": n[0], "message": {"from": {"id": u, "first_name": "Ім"}, "chat": {"id": u, "type": "private"}, "text": t}}
def cb(u, d): n[0] += 1; return {"update_id": n[0], "callback_query": {"id": "1", "from": {"id": u, "first_name": "Ім"}, "data": d, "message": {"message_id": 1, "chat": {"id": u, "type": "private"}}}}
def env(subs, page=None, **k):
    e = Env(**k); e.subs(subs); e.set_page(page or {"4.1": A, "5.1": OK}); e.run()
    def call(m, **p):
        e.calls.append((m, p))
        if m == "getUpdates" and "offset" not in p: r = list(q); q.clear(); return {"result": r}
        return {"ok": True}
    bot.call = call; return e
def go(e, *u):
    q.extend(u); e.sent.clear(); e.calls.clear(); bot.main()
    return [(str(p["chat_id"]), p.get("text", "")) for m, p in e.calls if m in ("sendMessage", "editMessageText")] + list(e.sent)
def has(out, who, part): return any(c == str(who) and part in t for c, t in out)
def put(**kw): bot.save_subs({**bot.load_subs(), **kw})
def one(at, old, new, day=T):
    h, m = map(int, at.split(":"))
    out, _ = bot.build({day: (real(2026, 12, 17, h, m), {"4.1": new})}, {day.isoformat(): {"4.1": old}} if old else {}, {"4.1": ""}, T, now=h * 60 + m)
    return (out[0][0].replace(bot.BOLD, "").replace(bot.UNBOLD, ""), out[0][1]) if out else ("", None)
NOW_TS = int(__import__("time").time())

# 1 /stop після іншого повідомлення
e = env({"200": "4.1", "100": "4.1"}); s = go(e, say(200, "дякую"), say(200, "/stop")); check("1", "200" not in bot.load_subs()["subs"] and has(s, 200, "Відписано"), s)
# 2 обірвана відповідь сайту: підтвердження збережене, графік надійде, коли сайт оживе
e = env({"200": "4.1", "100": "4.1"}); put(pending={"300": {"g": "4.1", "n": "Х", "t": NOW_TS}})
def cut(): raise http.client.IncompleteRead(b"")
e.fetch_hook = cut; s = go(e, cb(100, "ok:300")); check("2 збережено", "300" in bot.load_subs()["subs"] and has(s, 300, "не відповідає"), s)
s = go(e); check("2 вдруге не пишемо", s == [], s)
e.fetch_hook = None; s = go(e); check("2 графік після відновлення", has(s, 300, "14:00–16:00"), s); check("2 далі тихо", go(e) == [])
# 3 графіка немає
e = env({"200": "4.1", "100": "4.1"}); old_page = {"hydra:member": [{"rawHtml": "<p>Графік погодинних відключень на 16.12.2026</p><p>Група 4.1. Електроенергія є.</p>"}]}
e.page = old_page; put(pending={"300": {"g": "4.1", "n": "Х", "t": NOW_TS}}); s = go(e, cb(100, "ok:300"))
check("3 сказали новій людині", has(s, 300, bot.NO_TODAY) and not has(s, 200, "Графіка"), s)
hits = []; e.fetch_hook = lambda: hits.append(1); s = go(e); check("3 тихо й без зайвих завантажень", s == [] and not hits, (s, hits))
e.set_page({"4.1": A}); s = e.run(); check("3 з'явився графік", [c for c, _ in s] == ["300"], s)
# 4, 8, 13, 23 тексти
c, _ = one("12:00", None, st(("08:00", "10:00"), ("18:00", "20:00"))); check("4 перший", c.startswith("💡 Сьогодні 17.12: світла нема 18:00–20:00\n\nУже минули: 08:00–10:00\n"), c)
c, _ = one("12:00", st(("08:00", "10:00"), ("11:00", "13:00"), ("18:00", "20:00")), st(("08:00", "10:00"), ("11:00", "14:00"), ("16:00", "17:00"), ("18:00", "20:00")))
check("8 позначки", "Стало:\n11:00–14:00 (змінено)\n16:00–17:00 (нове)\n18:00–20:00\n\nНа 2 год більше без світла\n\nБуло:\n11:00–13:00\n18:00–20:00\n\nУже минули: 08:00–10:00" in c, c)
c, k = one("12:30", st(("08:00", "12:00"), ("18:00", "20:00")), st(("08:00", "09:00"), ("18:00", "21:00"))); check("13", "На 1 год більше" in c and k[3][0].startswith("на 1 год більше"), c)
c, _ = one("12:00", st(("08:00", "10:00")), st(("08:00", "10:00"), ("18:00", "20:00"))); check("8 раніше лише минуле", "Було: більше вимкнень не планували" in c, c)
c, _ = one("07:00", None, st(("08:00", "09:00"), ("12:00", "13:00"), ("18:00", "20:00"))); check("23", "світла нема:\n08:00–09:00\n12:00–13:00\n18:00–20:00" in c, c)
# 5 незвичні записи: показуємо текст сайту, а не частину годин
for s_ in ("з 08:00 до 10:00, з 14:00 по 16:00.", "з 08:00 до 10:00, з 14.00 до 16.00.", "з 08:00 до 10:00,", "з 22:00 до 02:00."):
    c, _ = one("07:00", None, "Електроенергії немає " + s_); check("5 " + s_, "❗ Група 4.1: Електроенергії немає " + s_ in c, c)
for s_ in (OK, st(("22:00", "24:00")), st(("20:00", "00:00")), st(("00:00", "00:00")), A + " Оновлено 17.12.2026."): check("5 звичайне", bot.known(s_), s_)
# 6 збій картинки чи однієї людини не зупиняє решту
e = Env(); e.subs({"200": "4.1", "300": "5.1"}); e.set_page({"4.1": A, "5.1": A}); bot.draw = lambda *a: 1 / 0
s = e.run(); check("6 текст без картинки", [c for c, _ in s] == ["200", "300"], s)
e = Env(); e.subs({"200": "4.1", "300": "4.1"}); e.set_page({"4.1": A}); e.send_hook = lambda c, t: 1 / 0 if c == "200" else None
s = e.run(); check("6 решта отримала", [c for c, _ in s] == ["300"], s); e.send_hook = None; check("6 повтор", [c for c, _ in e.run()] == ["200"])
# 7 незбережений вибір
e = env({"200": "4.1", "100": "4.1"}); s = go(e, cb(200, "t:5.1")); check("7", has(s, 200, "ще НЕ збережено: 4.1, 5.1"), s); s = go(e, cb(200, "d:ok")); check("7 збережено", bot.glist(bot.load_subs()["subs"]["200"]) == ["4.1", "5.1"])
# 11 окремий ключ і нечитабельний список
e = env({"200": "4.1", "100": "4.1"}); os.environ["SUBS_KEY"] = "K"; check("11 перехід на ключ без повторів", e.run() == [])
raw = open("subs.dat", "rb").read(); os.environ["SUBS_KEY"] = ""; check("11 токеном уже не відкрити", bot.load_subs() is None)
s = go(e); check("11 адмін знає", has(s, 100, "Не можу прочитати"), s); check("11 один раз", go(e) == []); check("11 файл цілий", open("subs.dat", "rb").read() == raw)
os.environ["SUBS_KEY"] = "K"; go(e); check("11 відновлення", "_locked" not in e.state() and "200" in bot.load_subs()["subs"]); os.environ.pop("SUBS_KEY")
# 12 запити
e = env({"100": "4.1"}); put(pending={"300": {"g": "4.1", "n": "Х", "t": NOW_TS}, "301": {"g": "4.1", "n": "Старий", "t": 1}}); s = go(e)
check("12 застарів", has(s, 301, "/start") and "301" not in bot.load_subs()["pending"], s); check("12 кнопка", has(go(e, cb(100, "ad:req")), 100, "Новий запит: Х, група 4.1"))
check("12 чужому ні", go(e, cb(300, "ad:req")) == []); bot.MAX_SUBS, m_ = 1, bot.MAX_SUBS; s = go(e, cb(100, "ok:300")); bot.MAX_SUBS = m_; check("12 місця немає, запит цілий", "300" in bot.load_subs()["pending"] and has(s, 100, "Місця немає"), s)
# 14, 15 картинка
check("14", REAL_DRAW(*one("07:00", A, OK)[1]) != REAL_DRAW(*one("07:00", None, OK)[1])); check("15", one("07:00", st(("17:00", "19:00"), ("20:00", "22:00")), st(("17:00", "19:00")))[1][1][0][3] == "Скасовано 20:00–22:00")
# 16, 17, 26 розбір сайту
H = lambda d, g, stamp="": f"<p>Графік погодинних відключень на {d}</p>{stamp}<p>Група {g}</p>"
f = bot.schedules([{"rawHtml": H("17.12.2026", "4.1. " + A)}, {"rawHtml": H("17.12.2026", "4.1. " + A, "<p>Інформація станом на 08:99 45.12.2026</p>")}], T); check("16 зіпсований запис", f[T][1]["4.1"] == A)
f = bot.schedules([{"rawHtml": H("17.12.2026", "4.1. " + A, "<p>Інформація станом на 24:00 16.12.2026</p>")}], T); check("16 24:00", f[T][0] == real(2026, 12, 17), f)
f = bot.schedules([{"rawHtml": H("17.12.2026", "4.1. " + A), "rawMobileHtml": H("17.12.2026", "5.1. " + OK)}], T); check("17", set(f[T][1]) == {"4.1", "5.1"}, f)
note = "НЕК «Укренерго» повідомляє про відміну застосування ГПВ на 17.12.2026. \nІнформація станом на {} 17.12.2026"
page = [{"rawHtml": H("17.12.2026", "4.1. " + A, "<p>Інформація станом на 10:00 17.12.2026</p>")}]
f = bot.schedules(page + [{"description": note.format("11:00")}], T); check("26 скасовано", f[T][1]["4.1"] == OK, f)
f = bot.schedules(page + [{"description": note.format("09:00")}], T); check("26 старіше за графік", f[T][1]["4.1"] == A, f)
for bad in (note.format("11:00").replace("ГПВ", "ГПВ з 14:00"), "Графік на 17.12.2026", note.format("11:00").replace("відміну", "часткову відміну")): check("26 сумнівне", bot.careful(bot.parse_cancel, bad) is None, bad)
# 20 розсилка
e = env({"100": "4.1", "200": "4.1"}); go(e, cb(100, "ad:bc")); go(e, say(100, "ОДИН")); go(e, cb(100, "ad:bc")); go(e, say(100, "ДВА"))
s = go(e, cb(100, "bc:yes:1")); check("20 стара кнопка", not has(s, 200, "") and has(s, 100, "старого тексту"), s); check("20 нова", has(go(e, cb(100, "bc:yes:2")), 200, "ДВА"))
go(e, cb(100, "ad:bc")); s = go(e, say(100, "я" * 3500)); check("20 задовгий", has(s, 100, "задовгий") and "draft" not in bot.load_subs(), s)
put(await_t=1); check("20 строк минув", has(go(e, say(100, "список")), 100, "Підписники (2)"))
# 21 відхилена людина
e = env({"100": "4.1"}); put(denied={"300": NOW_TS}); check("21 дата", has(go(e, say(300, "/start")), 300, "можна після")); check("21 один раз", go(e, say(300, "/start")) == [])
s = go(e, say(300, "/stop")); check("21 /stop", has(s, 300, "не підписаний") and "/start" not in str(s), s); check("21 розблоковано", has(go(e, cb(100, "ad:unb")), 300, "/start"))
# 24 відкритий файл без груп
e = env({"200": "4.1"}); raw = open("state.json").read(); check("24", "4.1" not in raw and "Електро" not in raw and bot.key_for("200") not in raw, raw[:200])
# графік зараз
e = env({"200": ["4.1", "5.1"], "100": "4.1"})
for t in ("/now", "який графік на сьогодні?"): s = go(e, say(200, t)); check("графік зараз", len(s) == 2 and has(s, 200, "14:00–16:00"), s)
check("графік зараз: далі тихо", go(e) == [] and e.run() == [])
print("OK" if not fails else f"ПОМИЛКИ: {fails}")
sys.exit(1 if fails else 0)
