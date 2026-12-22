import sys,os; import tempfile; sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..")); os.chdir(tempfile.mkdtemp())
import bot
NORM=lambda c:c.replace(bot.BOLD,'').replace(bot.UNBOLD,'').replace('змінився\n\nСтало: ','змінився ').replace('\n\nБуло','\nБуло')
from datetime import date,datetime
T=date(2026,12,16); Tm=date(2026,12,15); D=T.isoformat()
st=lambda *t:"Електроенергії немає "+", ".join(f"з {a} до {b}" for a,b in t)+"."
W={"1.1":"","2.1":""}
f1={T:(datetime(2026,12,15,19,40),{"1.1":st(("10:00","12:00")),"2.1":st(("13:00","15:00"))})}
m,s=bot.build_for(f1,{},W,Tm)
assert len(m)==2 and m[0][0].startswith("💡 Група 1.1 · Завтра 16.12: світла нема 10:00–12:00") and m[1][0].startswith("💡 Група 2.1 · Завтра 16.12: світла нема 13:00–15:00"),[c for c,_ in m]
assert s[D]=={"1.1":f1[T][1]["1.1"],"2.1":f1[T][1]["2.1"]}
assert [len(c[1][1]) for c in m]==[1,1]  # у кожній картинці одна група
# зміна лише 2.1: одне повідомлення, 1.1 мовчить
f2={T:(datetime(2026,12,16,9,5),{"1.1":st(("10:00","12:00")),"2.1":st(("14:00","15:00"))})}
m2,s2=bot.build_for(f2,s,W,T)
assert len(m2)==1 and NORM(m2[0][0]).startswith("🔄 Група 2.1 · Сьогодні 16.12: графік змінився 14:00–15:00") and "Було: 13:00–15:00" in NORM(m2[0][0]),[c for c,_ in m2]
assert s2[D]["2.1"]==f2[T][1]["2.1"] and s2[D]["1.1"]==f2[T][1]["1.1"]
# без змін: тиша
m3,_=bot.build_for(f2,s2,W,T); assert m3==[]
# одна група: підпис як раніше, без назви групи
m4,_=bot.build_for(f1,{},{"1.1":""},Tm); assert m4[0][0].startswith("💡 Завтра 16.12:"),m4[0][0]
# спільний чат з іменами: без змін, одне повідомлення
m5,_=bot.build_for(f1,{},{"1.1":"Мама","2.1":"Тато"},Tm); assert len(m5)==1
print("PERGROUP OK")
