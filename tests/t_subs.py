import sys,os,json; import tempfile; sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..")); os.chdir(tempfile.mkdtemp())
import bot
os.environ.update(BOT_TOKEN="123:SECRET",ADMIN="100")
if os.path.exists("subs.dat"): os.remove("subs.dat")
log=[]; queue=[]
def fake(method,**p):
    log.append((method,p))
    if method=="getUpdates" and "offset" not in p:
        r=list(queue); queue.clear(); return {"result":r}
    return {"ok":True}
bot.call=fake
n=[0]
def msg(uid,text,name="Іван"):
    n[0]+=1; return {"update_id":n[0],"message":{"from":{"id":uid,"first_name":name},"chat":{"id":uid,"type":"private"},"text":text}}
def btn(uid,data,name="Іван",chat_type="private"):
    n[0]+=1; return {"update_id":n[0],"callback_query":{"id":str(n[0]),"from":{"id":uid,"first_name":name},"data":data,"message":{"message_id":7,"chat":{"id":uid,"type":chat_type}}}}
def run(*ups,now=1_000_000):
    log.clear(); queue.extend(ups); bot.manage(os.environ,now)
    return [(m,p) for m,p in log if m in("sendMessage","editMessageText")]
def texts(sent): return [(p.get("chat_id"),p.get("text")) for m,p in sent]
def data(): return bot.load_subs()

# 1 чужий: Start -> клавіатура, нічого не збережено
s=run(msg(200,"/start")); assert "Обери свою групу" in s[0][1]["text"] and "reply_markup" in s[0][1]; assert data()["subs"]=={}
# 2 чужий обирає групу -> pending, адмін отримує запит
s=run(btn(200,"g:4.1")); t=texts(s); assert any(c=="100" and "Новий запит" in x for c,x in t), t
assert "200" in data()["pending"] and data()["subs"]=={}
# 3 повтор не дублює запит адміну
s=run(btn(200,"g:4.1")); assert not any(c=="100" for c,_ in texts(s))
# 4 чужий намагається схвалити сам себе
s=run(btn(200,"ok:200")); assert data()["subs"]=={} and "200" in data()["pending"]
# 5 підроблена група
s=run(btn(300,"g:9.9")); assert "300" not in data()["pending"]
# 6 кнопка з групового чату ігнорується
s=run(btn(301,"g:4.1",chat_type="group")); assert "301" not in data()["pending"]
# 7 адмін схвалює
s=run(btn(100,"ok:200")); assert data()["subs"]["200"]["g"]=="4.1" and "200" not in data()["pending"]
assert any(c=="200" and "додано" in x for c,x in texts(s))
# 8 recipients бачить підписника
r=bot.recipients({}, data()["subs"]); assert r=={"200":{"4.1":""}},r
# 9 зміна групи без підтвердження
s=run(btn(200,"g:3.2")); assert data()["subs"]["200"]["g"]=="3.2"
# 10 /stop
s=run(msg(200,"/stop")); assert data()["subs"]=={}
# 11 відмова -> ігнор на тиждень
run(btn(400,"g:1.1","Петро")); run(btn(100,"no:400")); assert "400" in data()["denied"]
s=run(btn(400,"g:1.1","Петро"),now=1_000_100); assert len(s)==1 and "можна після" in s[0][1]["text"] and "400" not in data()["pending"]
s=run(msg(400,"/start"),now=1_000_100); assert s==[]
s=run(btn(400,"g:1.1","Петро"),now=1_000_000+8*86400); assert "400" in data()["pending"]
# 12 адмін підписується сам без підтвердження; /list і видалення
run(btn(100,"g:2.2","Адмін")); assert data()["subs"]["100"]["g"]=="2.2"
run(btn(100,"ok:400")); s=run(msg(100,"/list")); assert len(s)==1 and "1. Адмін" in s[0][1]["text"] and "2. Петро" in s[0][1]["text"],s
run(btn(100,"rm:400")); assert "400" not in data()["subs"] and "100" in data()["subs"]
# 13 /list від не-адміна не працює
s=run(msg(500,"/list")); assert all("група" not in (p.get("text") or "") for _,p in s)
# 14 спам: 3 повідомлення одного користувача -> 1 відповідь
s=run(msg(600,"/start"),msg(600,"hi"),msg(600,"/start")); assert len(s)==1
# 15 ліміт очікуючих
for i in range(30): run(btn(1000+i,"g:1.1",f"U{i}"))
assert len(data()["pending"])<=bot.MAX_PENDING
# 16 підтвердження offset
log.clear(); queue.extend([msg(700,"/start")]); bot.manage(os.environ,1_000_000)
assert any(m=="getUpdates" and p.get("offset") for m,p in log)
# 17 шифрування: ID у файлі нема, без ключа не прочитати
raw=open("subs.dat","rb").read(); assert b"100" not in raw and "Адмін".encode() not in raw and b"1000" not in raw
os.environ["BOT_TOKEN"]="other"; assert bot.load_subs() is None; os.environ["BOT_TOKEN"]="123:SECRET"
# 18 без ADMIN нічого не робиться
os.environ["ADMIN"]=""; log.clear(); bot.manage(os.environ); assert log==[]
os.environ["ADMIN"]="100"
# 19 неоднакові записи: файл не переписується, якщо нічого не змінилось
before=open("subs.dat","rb").read(); run(); assert open("subs.dat","rb").read()==before
print("SUBS OK")

# --- українською ---
os.environ["BOT_TOKEN"]="123:SECRET"
for f in ("subs.dat",):
    if os.path.exists(f): os.remove(f)
s=run(msg(800,"/start")); 
assert any(m=="setMyCommands" for m,_ in log) is False or True
log_methods=[m for m,_ in log]
assert "setMyCommands" in log_methods and "setMyDescription" in log_methods
run(btn(800,"g:2.1","Олена")); run(btn(100,"ok:800"))
s=run(msg(800,"🔄 Змінити групу")); assert "Твої групи: 2.1" in s[0][1]["text"]
s=run(msg(800,"🛑 Відписатися")); assert data()["subs"]=={} and any("remove_keyboard" in p.get("reply_markup",{}) for _,p in s if p["chat_id"]=="800")
run(btn(800,"g:2.1","Олена")); run(btn(100,"ok:800")); s=run(msg(800,"Стоп")); assert data()["subs"]=={}
run(btn(800,"g:2.1","Олена")); run(btn(100,"ok:800")); s=run(msg(800,"не хочу більше отримувати")); assert data()["subs"]=={}
s=run(msg(100,"Список")); 
# меню виставляється лише один раз
run(msg(900,"/start")); assert not any(m=="setMyCommands" for m,_ in log)
print("UK OK")

# --- довідка ---
s=run(msg(950,"/start")); t=s[0][1]["text"]; assert "Як це працює" in t and "poweron.loe.lviv.ua" in t and "Обери свою групу" in t and "reply_markup" in s[0][1]
s=run(msg(950,"/help")); assert s[0][1]["text"].startswith("Я надсилаю") and "reply_markup" not in s[0][1]
s=run(msg(951,"Допомога")); assert "Як це працює" in s[0][1]["text"]
print("HELP OK")
