from lib import *
import time
orig_draw = bot.draw
print("== швидкість і запит до Telegram")
e = Env(); bot.draw = orig_draw
e.subs({str(1000 + i): GR for i, GR in enumerate((["1.1", "2.1", "3.2", "4.1", "5.1", "6.2"] * 9)[:50])})
e.set_page({g: st((f"{h:02d}:00", f"{h:02d}:30")) for g, h in zip(["1.1", "2.1", "3.2", "4.1", "5.1", "6.2"], [8, 9, 10, 11, 12, 13])},
           {g: OK for g in ["1.1", "2.1", "3.2", "4.1", "5.1", "6.2"]})
t0 = time.time(); s = e.run(); dt = time.time() - t0
check("S1 50 людей отримали по 2 повідомлення", len(s) == 100, len(s)); check("S1 швидко (<20 с)", dt < 20, dt)
# запит до Telegram: з картинкою і без; службові позначки не просочуються
r = bot.request_for("1", f"x {bot.BOLD}Стало:{bot.UNBOLD} <1>", b"PNG"); body = r.data.decode("utf-8", "ignore")
check("S2 sendPhoto", r.full_url.endswith("sendPhoto") and "<b>Стало:</b>" in body and "&lt;1&gt;" in body and "\x01" not in body)
r = bot.request_for("1", f"x {bot.BOLD}Стало:{bot.UNBOLD}", None); check("S2 sendMessage", r.full_url.endswith("sendMessage") and "%01" not in r.data.decode())
print("OK" if not fails else f"ПОМИЛКИ: {fails}")
sys.exit(1 if fails else 0)
