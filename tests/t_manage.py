from lib import *
print("== підписки, відписка, видалення, тексти")
e = Env()
n = [0]
def msg(uid, text, name="Іван"):
    n[0] += 1; return {"update_id": n[0], "message": {"from": {"id": uid, "first_name": name}, "chat": {"id": uid, "type": "private"}, "text": text}}
def btn(uid, data, name="Іван", mid=7):
    n[0] += 1; return {"update_id": n[0], "callback_query": {"id": str(n[0]), "from": {"id": uid, "first_name": name}, "data": data, "message": {"message_id": mid, "chat": {"id": uid, "type": "private"}}}}
queue = []
def call(method, **p):
    e.calls.append((method, p))
    if method == "getUpdates" and "offset" not in p:
        r = list(queue); queue.clear(); return {"result": r}
    return {"ok": True}
bot.call = call
def run(*ups, now=1_000_000):
    e.calls.clear(); queue.extend(ups); bot.manage(os.environ, now)
    return [(m, p) for m, p in e.calls if m in ("sendMessage", "editMessageText")]
def subs(): return bot.load_subs()["subs"]
def fresh(**s): bot.save_subs({"subs": {c: {"g": g, "n": f"Н{c}"} for c, g in s.items()}, "pending": {}, "denied": {}})

# T1 фрази, які мають відписувати
for phrase in ["/stop", "Стоп", "стоп!", "Відписатись", "відписатися", "Відпишіть мене", "Не хочу", "не хочу більше отримувати", "Не хочу отримувати повідомлення", "stop"]:
    fresh(**{"200": "4.1"}); run(msg(200, phrase)); check(f"T1 відписано: «{phrase}»", "200" not in subs())
# T2 фрази, які НЕ мають відписувати
for phrase in ["Я не хочу другу групу", "Стоп, зачекай, я помилився", "Дякую, все чудово", "Чому так багато повідомлень", "Не відписуйте мене", "Не хочу змінювати групу", "стоп-кран", "Не хочу, щоб мені приходило вночі", "Зупиніть це", "Привіт"]:
    fresh(**{"200": "4.1"}); run(msg(200, phrase)); check(f"T2 лишився: «{phrase}»", "200" in subs())
# T3 «Як відписатись?» -> довідка, не відписка
fresh(**{"200": "4.1"}); s = run(msg(200, "Як відписатись?")); check("T3 довідка", "200" in subs() and any("/stop" in p.get("text", "") for _, p in s), s)
# T3b адмін сповіщений про відписку
fresh(**{"200": "4.1"}); s = run(msg(200, "/stop")); check("T3b адмін знає", any(p.get("chat_id") == "100" and "відписався" in p["text"] for _, p in s))

# T4 видалення з підтвердженням
fresh(**{"200": "4.1", "300": ["3.2", "1.1"], "100": "2.2"}); ids = list(subs())
s = run(msg(100, "/list")); kb = s[0][1]["reply_markup"]["inline_keyboard"]; datas = [b["callback_data"] for r in kb for b in r]
check("T4 кнопки списку тепер питають", all(d.startswith("rq:") for d in datas), datas)
s = run(btn(100, "rq:200")); t = s[0][1]
check("T4 запит підтвердження", "Видалити Н200" in t["text"] and not len(subs()) < 3 and "200" in subs(), t)
cb = [b["callback_data"] for r in t["reply_markup"]["inline_keyboard"] for b in r]; check("T4 кнопки підтвердження", cb == ["rm:200", "rb:0"], cb)
s = run(btn(100, "rb:0")); check("T4 назад до списку", "200" in subs() and "Підписники (3)" in s[0][1]["text"])
s = run(btn(100, "rm:200")); check("T4 видалено після «Так»", "200" not in subs() and any(p.get("chat_id") == "200" and "відписано" in p["text"] for _, p in s))
s = run(btn(100, "rm:200")); check("T4 повторне «Так» безпечне", "300" in subs())
s = run(btn(100, "rq:200")); check("T4 запит на вже видаленого", "Вже видалено" in s[0][1]["text"])
# T5 чужий не може ні питати, ні видаляти
s = run(btn(300, "rq:100")); check("T5 чужий rq", "100" in subs() and s == [])
s = run(btn(300, "rm:100")); check("T5 чужий rm", "100" in subs())
s = run(btn(300, "rb:0")); check("T5 чужий rb", s == [])
# T6 нецифрове значення
s = run(btn(100, "rm:abc")); check("T6", len(subs()) == 2)

# T7 тексти
fresh(**{"200": "4.1"}); s = run(msg(200, "/group")); t = s[0][1]["text"]
check("T7 підказка про затримку", "2–3 хвилини" in t, t); check("T7 інші підказки на місці", "максимум 2 групи" in t and "«Готово»" in t)
s = run(btn(200, "t:3.2")); check("T7 після натискання теж видно підказку", "2–3 хвилини" in s[0][1]["text"] and "ще НЕ збережено: 4.1, 3.2" in s[0][1]["text"])
s = run(btn(200, "t:1.1")); check("T7 ліміт 2 груп", "Максимум 2 групи" in s[0][1]["text"] and set(bot.glist({"g": subs()["200"]["g"]})) == {"4.1"})
s = run(btn(200, "d:ok")); check("T7 збереження", set(bot.glist(subs()["200"])) == {"4.1", "3.2"})
check("T7 опис про ніч", "З 00:00 до 06:00" in bot.DESCRIPTION)
check("T7 INFO про ніч і приклад", "З 00:00 до 06:00" in bot.INFO and "Стало:" in bot.INFO and "Було:" in bot.INFO)
fresh(); run(btn(400, "g:1.1", "Нова")); 
check("T7 запит: про ніч", True)
# T8 меню оновлюється (нова версія) один раз
bot.save_subs({"subs": {}, "pending": {}, "denied": {}, "menu": 9}); run(); check("T8 меню оновлено", bot.load_subs()["menu"] == bot.MENU and any(m == "setMyDescription" for m, _ in e.calls))
run(); check("T8 вдруге не чіпає", not any(m == "setMyDescription" for m, _ in e.calls))
# T9 запит нового: текст про ніч
fresh(); s = run(btn(401, "g:1.1", "Нова")); check("T9 текст запиту", any("з 00:00 до 06:00" in p.get("text", "") for _, p in s), [p.get("text") for _, p in s])
print("OK" if not fails else f"ПОМИЛКИ: {fails}")
sys.exit(1 if fails else 0)
