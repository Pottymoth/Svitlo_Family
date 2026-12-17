import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'t_subs.py')).read().split("# 1 чужий")[0])
import bot
d=bot.load_subs(); d["subs"]={"200":{"g":"4.1","n":"Олег"},"201":{"g":"3.2","n":"Марія"}}; bot.save_subs(d)
# /group: вікно вибору з ✅ біля поточної
s=run(msg(200,"/group","Олег")); p=s[0][1]
assert "Твої групи: 4.1" in p["text"]; kb=p["reply_markup"]["inline_keyboard"]
assert any(b["text"]=="✅ 4.1" for r in kb for b in r) and kb[-1][0]["text"]=="Готово"
# додаємо 3.2
s=run(btn(200,"t:3.2")); e=[p for m,p in s if m=="editMessageText"][0]
assert "4.1, 3.2" in e["text"] and sum(b["text"].startswith("✅") for r in e["reply_markup"]["inline_keyboard"] for b in r)==2
# третя не додається
s=run(btn(200,"t:1.1")); e=[p for m,p in s if m=="editMessageText"][0]; assert "Максимум 2" in e["text"] and "1.1" not in e["text"].split("\n")[0]
# до Готово підписка не змінена
assert bot.load_subs()["subs"]["200"]["g"]=="4.1"
# Готово
s=run(btn(200,"d:ok")); e=[p for m,p in s if m=="editMessageText"][0]; assert "Збережено: групи 4.1, 3.2" in e["text"], e
assert bot.glist(bot.load_subs()["subs"]["200"])==["4.1","3.2"]
# recipients і список
r=bot.recipients({},bot.load_subs()["subs"]); assert r["200"]=={"4.1":"","3.2":""} and r["201"]=={"3.2":""}
s=run(btn(100,"ad:list")); t=s[0][1]["text"]; assert "Олег, групи 4.1 + 3.2" in t and "Марія, група 3.2" in t, t
# прибрати одну; не можна прибрати останню
run(msg(200,"/group","Олег")); run(btn(200,"t:4.1")); s=run(btn(200,"d:ok")); assert bot.glist(bot.load_subs()["subs"]["200"])==["3.2"]
run(msg(200,"/group","Олег")); s=run(btn(200,"t:3.2")); e=[p for m,p in s if m=="editMessageText"][0]; assert "хоча б одна" in e["text"]
# чужий (не підписник) кнопки не діє
s=run(btn(999,"t:1.1")); assert "999" not in bot.load_subs()["subs"]
# відписка двогрупника
run(msg(200,"/group","Олег")); run(btn(200,"t:4.1")); run(btn(200,"d:ok"))
s=run(msg(200,"/stop","Олег")); assert any(c=="100" and "групи 3.2, 4.1" in x for c,x in texts(s)), texts(s)
print("MULTI OK")
