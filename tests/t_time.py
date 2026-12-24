from lib import *
print("== котра зараз година, обіцянки, стійкість")
T = date(2026, 12, 15); D = T.isoformat()
def one(at, old, new, day=T):
    h, m = map(int, at.split(":")); now = h * 60 + m
    out, state = bot.build({day: (real(2026, 12, 15, h, m), {"4.1": new})}, {day.isoformat(): {"4.1": old}} if old else {}, {"4.1": ""}, T, now=now)
    assert state[day.isoformat()]["4.1"] == new
    return (out[0][0].replace(bot.BOLD, "").replace(bot.UNBOLD, ""), out[0][1]) if out else ("", None)
# справжні випадки з історії 13–18.12
c, k = one("17:40", st(("08:30", "10:30"), ("18:00", "19:30")), st(("08:30", "10:30")))
check("1 скасовано останнє", c.startswith("✅ Сьогодні 15.12: вимкнення 18:00–19:30 скасовано, більше вимкнень не буде!\n\nБуло:") and "Лишилось" not in c and "🔗" in c and k[3] is None, c)
c, _ = one("07:00", st(("08:30", "10:30"), ("18:00", "19:30")), st(("08:30", "10:30")))
check("1 зранку «Лишилось» є", "Лишилось: 08:30–10:30" in c, c)
c, _ = one("12:00", st(("08:00", "10:00"), ("14:00", "15:00"), ("18:00", "20:00")), st(("08:00", "10:00"), ("14:00", "15:00")))
check("1 «Лишилось» лише майбутнє", "Лишилось: 14:00–15:00\n" in c, c)
c, _ = one("17:40", st(("16:00", "18:00")), OK); check("2 до кінця дня", "до кінця дня світло буде!" in c and "весь день" not in c, c)
c, _ = one("10:00", st(("16:00", "18:00")), OK); check("2 весь день", "світло буде весь день!" in c, c)
c, _ = one("20:31", OK, st(("11:30", "15:00"))); check("3 хибна тривога: тиша", c == "", c)
c, _ = one("20:40", st(("11:30", "15:00")), OK); check("3 відбій хибної: тиша", c == "", c)
c, k = one("08:31", st(("16:00", "19:30")), st(("08:30", "11:30"), ("16:00", "19:30")))
check("4 перший рядок", c.startswith("🔄 Сьогодні 15.12: графік змінився\n\nСтало: ") and k[3][0] == "на 3 год більше без світла", c)
c, _ = one("17:40", st(("16:00", "20:00")), st(("16:00", "17:00"))); check("вимкнення вже закінчили", c.startswith("✅ Сьогодні 15.12: вимкнень більше не буде!") and "Стало: 16:00–17:00" in c, c)
c, _ = one("20:00", None, st(("08:30", "10:30"))); check("новенький увечері", "вимкнень більше не буде ✅\n\nУже минули: 08:30–10:30" in c, c)
c, _ = one("20:00", OK, st(("08:30", "10:30")), T + timedelta(days=1)); check("завтра: година не заважає", c.startswith("🔄 Завтра 16.12: графік змінився"), c)
check("13 доба", bot.intervals(st(("00:00", "00:00"))) == [("00:00", "24:00")] and bot.intervals(st(("20:00", "00:00"))) == [("20:00", "24:00")])
c, k = one("12:31", st(("08:30", "10:30"), ("16:00", "19:30")), st(("08:30", "10:30"), ("17:00", "19:30"))); check("12 минуле бліде", k[1][0][2] == [bot.PAST, "ЗМІНЕНО"], k)
c, k = one("09:30", st(("08:30", "10:30"), ("16:00", "19:30")), st(("08:30", "10:30"), ("17:00", "19:30"))); check("12 поточне не бліде", k[1][0][2] == [False, "ЗМІНЕНО"], k)
# тиша після «минулих» змін стосується й повного запуску
e = Env(hour=20, minute=31); e.subs({"200": "4.1"}); e.set_page({"4.1": OK}); e.run(); e.set_page({"4.1": st(("11:30", "15:00"))}); check("3 повний запуск", e.run() == [])
# 7–9
A, B = st(("14:00", "16:00")), st(("17:00", "18:00")); queue = []; n = [0]
def env(subs):
    e = Env(); e.subs(subs); e.set_page({"4.1": A, "3.2": B, "1.1": A}); e.run()
    def call(m, **p):
        e.calls.append((m, p))
        if m == "getUpdates" and "offset" not in p: r = list(queue); queue.clear(); return {"result": r}
        return {"ok": True}
    bot.call = call; return e
def cb(u, d): n[0] += 1; return {"update_id": n[0], "callback_query": {"id": "1", "from": {"id": u, "first_name": "Ім"}, "data": d, "message": {"message_id": 1, "chat": {"id": u, "type": "private"}}}}
def say(u, t): n[0] += 1; return {"update_id": n[0], "message": {"from": {"id": u, "first_name": "Ім"}, "chat": {"id": u, "type": "private"}, "text": t}}
def go(e, *u):
    queue.extend(u); e.sent.clear(); e.calls.clear(); bot.main()
    return " ".join(p.get("text", "") for m, p in e.calls if m in ("sendMessage", "editMessageText")), list(e.sent)
e = env({"200": ["4.1", "3.2"], "100": "4.1"})
t, s = go(e, cb(200, "d:ok")); check("7 без змін", "Без змін" in t and "надішлю" not in t and s == [], (t, s))
t, s = go(e, cb(200, "t:3.2"), cb(200, "d:ok")); check("7 прибрав групу", "Збережено: група 4.1" in t and "надішлю" not in t and s == [], (t, s))
t, s = go(e, cb(200, "t:3.2"), cb(200, "d:ok")); check("7 повернув групу: графік прийшов", "Графік групи 3.2 надішлю" in t and len(s) == 1 and "Група 3.2" in s[0][1], (t, s))
check("7 далі тихо", go(e)[1] == [] and e.run() == [])
go(e, say(200, "/stop")); go(e, say(200, "/start"), cb(200, "g:4.1")); t, s = go(e, cb(100, "ok:200")); check("7 повернувся за кілька хвилин", len(s) == 1 and s[0][0] == "200", s)
check("7 службове поле не зберігаємо", "fresh" not in bot.load_subs())
e = env({"200": ["4.1", "3.2"], "100": "4.1"}); t, s = go(e, cb(200, "g:1.1")); check("8 дві групи цілі", bot.load_subs()["subs"]["200"]["g"] == ["4.1", "3.2"] and "Твої групи" in t and s == [], t)
t, s = go(e, cb(100, "g:4.1")); check("8 та сама група", "вже обрана група 4.1" in t and s == [], t)
t, s = go(e, cb(100, "g:1.1")); check("8 одна група міняється як раніше", bot.load_subs()["subs"]["100"]["g"] == "1.1" and len(s) == 1, (t, s))
t, s = go(e, {"update_id": 9000, "callback_query": {"id": "1", "from": {"id": 100}, "data": "ok:5"}}, say(300, "/start"))
check("9 решта оброблена й підтверджена", "Привіт" in t and any("offset" in p for m, p in e.calls if m == "getUpdates"), t)
print("OK" if not fails else f"ПОМИЛКИ: {fails}")
sys.exit(1 if fails else 0)
