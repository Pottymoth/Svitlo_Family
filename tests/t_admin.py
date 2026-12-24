import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'t_subs.py')).read().split("# 1 чужий")[0])
# підписники: двоє
d=bot.load_subs(); d["subs"]={"200":{"g":"4.1","n":"Олег"},"201":{"g":"3.2","n":"Марія"}}; bot.save_subs(d)
# /admin
s=run(msg(100,"/admin")); assert "Панель адміна" in s[0][1]["text"] and "Підписників: 2" in s[0][1]["text"] and s[0][1]["chat_id"]=="100"
# чужий не бачить панелі і не може кнопки
s=run(msg(200,"/admin")); assert not any("Панель" in (p.get("text") or "") for _,p in s)
s=run(btn(200,"ad:list")); assert s==[]
# список: одним повідомленням, нумерований
s=run(btn(100,"ad:list")); t=s[0][1]["text"]; assert t.startswith("👥 Підписники (2)") and "1. Олег, група 4.1" in t and "2. Марія, група 3.2" in t, t
assert len([1 for m,p in s if m=="sendMessage"])==1
kb=s[0][1]["reply_markup"]["inline_keyboard"][0]; assert [b["text"] for b in kb]==["✖ 1","✖ 2"]
# текстове «список» теж
s=run(msg(100,"список")); assert "1. Олег" in s[0][1]["text"]
# відписка: адмін отримує сповіщення
s=run(msg(201,"/stop","Марія")); assert any(c=="100" and "Марія" in x and "відписався" in x for c,x in texts(s)), texts(s)
assert "201" not in bot.load_subs()["subs"]
# видалення з панелі → оновлений список і повідомлення людині
d=bot.load_subs(); d["subs"]["201"]={"g":"3.2","n":"Марія"}; bot.save_subs(d)
s=run(btn(100,"rm:200")); assert any(m=="editMessageText" and "Видалено: Олег" in p["text"] and "1. Марія" in p["text"] for m,p in s), s
assert any(c=="200" and "відписано" in x.lower() for c,x in texts(s)); assert list(bot.load_subs()["subs"])==["201"]
# чужий не може видаляти
s=run(btn(201,"rm:201")); assert "201" in bot.load_subs()["subs"]
# розсилка: чужий не може
s=run(btn(201,"ad:bc"),msg(201,"привіт всім")); assert bot.load_subs().get("await")!="bc" and "draft" not in bot.load_subs()
# розсилка адміном
s=run(btn(100,"ad:bc")); assert "Напиши текст" in s[0][1]["text"] and bot.load_subs()["await"]=="bc"
s=run(msg(100,"Бот оновлено, дякую")); assert "Надіслати цей текст підписникам (1)" in s[0][1]["text"], s
assert "reply_markup" in s[0][1] and bot.load_subs()["draft"]["t"]=="Бот оновлено, дякую"
yes=lambda: f'bc:yes:{bot.load_subs()["drafts"]}'; no=lambda: yes().replace("yes","no")
# без підтвердження нікому нічого
s=run(btn(100,no())); assert not any(c=="201" for c,_ in texts(s)) and "draft" not in bot.load_subs()
# підтвердження
run(btn(100,"ad:bc")); run(msg(100,"Текст для всіх"))
s=run(btn(100,yes())); assert any(c=="201" and x=="Текст для всіх" for c,x in texts(s)), texts(s)
assert any(m=="editMessageText" and "Надіслано: 1 з 1" in p["text"] for m,p in s)
# повторне «так» нічого не шле
s=run(btn(100,yes())); assert not any(c=="201" for c,_ in texts(s))
# скасувати текстом
run(btn(100,"ad:bc")); s=run(msg(100,"скасувати")); assert "Скасовано" in s[0][1]["text"] and "draft" not in bot.load_subs()
# команда під час очікування не стає текстом розсилки
run(btn(100,"ad:bc")); s=run(msg(100,"/admin")); assert "Панель" in s[0][1]["text"] and "draft" not in bot.load_subs()
# кілька повідомлень адміна за один запуск обробляються (ліміт «одна відповідь» його не стосується)
s=run(msg(100,"/admin"),msg(100,"список")); assert len([1 for m,p in s if m=="sendMessage"])==2
# чужий: ліміт лишається
s=run(msg(400,"/start"),msg(400,"/start")); assert len([1 for m,p in s if m=="sendMessage"])==1
print("ADMIN OK")
