import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'t_subs.py')).read().split("# 1 чужий")[0])
import bot
# чужий просить, адмін відхиляє
run(btn(700,"g:6.1","Oleh")); run(btn(100,"no:700"))
d=bot.load_subs(); assert "700" in d["denied"]
s=run(msg(700,"/start","Oleh")); assert [x for c,x in texts(s) if c=="700" and "можна після" in x], "одна відповідь із датою"
s=run(msg(700,"/start","Oleh")); assert not any(c=="700" for c,_ in texts(s)), "далі мовчимо"
s=run(msg(100,"/admin")); t=s[0][1]; assert "Відхилених: 1" in t["text"] and any("Розблокувати" in b["text"] for r in t["reply_markup"]["inline_keyboard"] for b in r)
# чужий не може розблокувати
s=run(btn(700,"ad:unb")); assert "700" in bot.load_subs()["denied"]
# адмін розблоковує
s=run(btn(100,"ad:unb")); assert any("Розблоковано: 1" in x for _,x in texts(s)), texts(s); assert bot.load_subs()["denied"]=={}
# після розблокування людина знову може надіслати запит, і потрібне підтвердження адміна
s=run(btn(700,"g:6.1","Oleh")); assert any(c=="100" and "Новий запит" in x for c,x in texts(s)); assert "700" not in bot.load_subs()["subs"]
s=run(msg(100,"/admin")); assert "Розблокувати" not in str(s[0][1]["reply_markup"])
print("UNBLOCK OK")
