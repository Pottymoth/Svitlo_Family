import sys,os; import tempfile; sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..")); os.chdir(tempfile.mkdtemp())
import bot
NORM=lambda c:c.replace(bot.BOLD,'').replace(bot.UNBOLD,'').replace('змінився\n\nСтало: ','змінився ').replace('\n\nБуло','\nБуло')
from datetime import date,datetime
T=date(2026,12,16); Tm=date(2026,12,15)
def st(*t): return "Електроенергії немає "+", ".join(f"з {a} до {b}" for a,b in t)+"." if t else "Електроенергія є."
W={"4.1":""}
def run(day,today,old,new,stamp=datetime(2026,12,16,17,55)):
    found={day:(stamp,{"4.1":new})}
    m,_=bot.build(found,{day.isoformat():{"4.1":old}} if old else {},W,today)
    return m
cases={
 "first":      (Tm,Tm.replace(day=15),None,st(("11:00","13:00"))),
}
def show(name,m):
    print("==",name)
    for c,card,*_ in m: print(c); print(card[0],card[1],card[3])
    return m
# 1 перший графік на завтра
m=show("first",run(T,Tm,None,st(("11:00","13:00"))))
assert m[0][0].startswith("💡 Завтра 16.12: світла нема 11:00–13:00")
# 2 додалось
m=show("added",run(T,T,st(("11:00","13:00")),st(("11:00","13:00"),("18:00","20:00"))))
c,card,*_=m[0]; c=NORM(c); assert c.startswith("🔄 Сьогодні 16.12: графік змінився 11:00–13:00, 18:00–20:00 (нове)\n\nНа 2 год більше без світла") and "Було: 11:00–13:00" in c
assert card[1][0][2]==[False,True] and card[3][0]=="на 2 год більше без світла"
# 3 скорочено
m=show("shortened",run(T,T,st(("11:00","13:00"),("18:00","20:00")),st(("11:00","13:00"),("19:00","20:00"))))
c,card,*_=m[0]; c=NORM(c); assert "19:00–20:00 (змінено)\n\nНа 1 год менше без світла" in c and card[1][0][2]==[False,"ЗМІНЕНО"] and card[3][0]=="на 1 год менше без світла"
# 4 скасовано частково
m=show("cancelled part",run(T,T,st(("11:00","13:00"),("18:00","20:00")),st(("11:00","13:00"))))
c,card,*_=m[0]; c=NORM(c); assert "вимкнення 18:00–20:00 скасовано! (на 2 год менше без світла)" in c and "Лишилось: 11:00–13:00" in c and card[1][0][3]=="Скасовано 18:00–20:00"
# 5 скасовано все
m=show("cancelled all",run(Tm,Tm.replace(day=15),st(("08:00","11:30")),"Електроенергія є."))
c,card,*_=m[0]; c=NORM(c); assert "вимкнень більше немає, світло буде весь день!" in c and "(−" not in c and card[1][0][1]==[]
# 6 з'явилось після «світло є»
m=show("appeared",run(T,T,"Електроенергія є.",st(("18:00","20:00"))))
assert "На 2 год більше без світла" in m[0][0] and "вимкнень не було" in m[0][0]
# 7 перший «світло є»
m=show("first clear",run(T,T,None,"Електроенергія є."))
assert "світло є весь день ✅" in m[0][0]
# малюємо всі картинки
import io
from PIL import Image
for i,(name,args) in enumerate([("added",(T,T,st(("11:00","13:00")),st(("11:00","13:00"),("18:00","20:00")))),("cancel",(T,T,st(("11:00","13:00"),("18:00","20:00")),st(("11:00","13:00")))),("all",(Tm,Tm,st(("08:00","11:30")),"Електроенергія є.")),("short",(T,T,st(("11:00","13:00"),("18:00","20:00")),st(("11:00","13:00"),("19:00","20:00"))))]):
    c,card,*_=run(*args)[0]; png=bot.draw(*card); assert png
    Image.open(io.BytesIO(png)).resize((540,int(Image.open(io.BytesIO(png)).height/2))).save(f"real_{name}.png")
print("ALL OK")
