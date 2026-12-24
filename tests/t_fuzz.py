from lib import *
import random, re
orig_draw = bot.draw
seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 40
base = int(sys.argv[2]) if len(sys.argv) > 2 else 0
print(f"== випадкові сценарії: {seeds} серій від {base}")
GROUPS = ["1.1", "2.1", "3.2", "4.1"]
def rnd_status(r):
    k = r.random()
    if k < .2: return OK
    if k < .27: return "Графік уточнюється"
    n = r.choice([1, 1, 2, 3, 4, 6])
    slots = sorted(r.sample(range(0, 48), min(48, n * 2)))
    iv = [(slots[i], slots[i + 1]) for i in range(0, len(slots) - 1, 2)]
    return st(*[(f"{a // 2:02d}:{a % 2 * 30:02d}", f"{b // 2:02d}:{b % 2 * 30:02d}") for a, b in iv])
def rnd_page(r, prev):
    p = {g: (prev[g] if prev and r.random() < .55 else rnd_status(r)) for g in GROUPS}
    return p
total = 0
for seed in range(base, base + seeds):
    r = random.Random(seed)
    e = Env(hour=r.choice([6, 12, 23]))
    e.subs({"200": r.choice(GROUPS), "201": r.sample(GROUPS, 2), "100": r.choice(GROUPS)})
    use_real = seed % 8 == 0
    if use_real:
        def checked(*a, **k):
            png = orig_draw(*a, **k); check(f"[{seed}] картинка намальована", (a[1] == [] and png is None) or (isinstance(png, bytes) and png[:4] == b'\x89PNG'), a[:2]); return png
        bot.draw = checked
    prev_t = prev_n = None; had_prev = False
    for step in range(10):
        today = rnd_page(r, prev_t); tomorrow = rnd_page(r, prev_n) if r.random() < .8 else None
        same = (had_prev and today == prev_t and tomorrow == prev_n)
        flaky = r.random() < .25
        if flaky:
            e.send_hook = lambda c, t, rr=r: (_ for _ in ()).throw(OSError("net")) if rr.random() < .4 else None
        else:
            e.send_hook = None
        e.set_page(today, tomorrow)
        try:
            s = e.run()
        except SystemExit as x:
            check(f"[{seed}.{step}] SystemExit", False, x); continue
        except Exception as x:
            check(f"[{seed}.{step}] виняток", False, repr(x)); import traceback; traceback.print_exc(); break
        total += len(s)
        for c, t in s:
            check(f"[{seed}.{step}] довжина", len(t) <= 1024, len(t))
            check(f"[{seed}.{step}] посилання", "poweron.loe.lviv.ua" in t)
            plain = t.replace(bot.BOLD, "").replace(bot.UNBOLD, "")
            check(f"[{seed}.{step}] нема службових", "\x01" not in plain and "\x02" not in plain and "None" not in plain and "{" not in plain, plain)
            check(f"[{seed}.{step}] нема старих мінусів", "(−" not in plain and "(+" not in plain, plain)
            check(f"[{seed}.{step}] без «години ті самі»", "години ті самі" not in plain)
            if "Лишилось" in plain:
                check(f"[{seed}.{step}] відступ", "\n\nЛишилось:" in plain, plain)
            if "світло буде весь день" in plain or "світло є весь день" in plain:
                check(f"[{seed}.{step}] нейтральне посилання", "Чому немає" not in plain, plain)
            req = bot.request_for(c, t, b"PNG"); body = req.data.decode("utf-8", "ignore")
            check(f"[{seed}.{step}] HTML-підпис", "\x01" not in body and (bot.BOLD not in t or "<b>Стало:</b>" in body or "<b>" in body))
        if same and not flaky and e.clock.hour >= 6:
            check(f"[{seed}.{step}] ті самі дані -> тихо", s == [], s[:1])
        if e.clock.hour < 6:
            check(f"[{seed}.{step}] ніч", s == [])
        stt = e.state()
        for k in stt:
            check(f"[{seed}.{step}] ключ стану", k in ("_full", "_fails", "_owed") or re.fullmatch(r"[0-9a-f]{16}", k), k)
        # відновлення після збоїв: чистий запуск, і ще один чистий = тиша
        if flaky:
            e.send_hook = None; e.run(); s2 = e.run(); check(f"[{seed}.{step}] збіжність після збою", s2 == [], s2[:1])
        if e.clock.hour >= 6:
            e.send_hook = None
            s3 = e.run(); check(f"[{seed}.{step}] повтор тих самих даних тихий", s3 == [], s3[:1])
        prev_t, prev_n, had_prev = today, tomorrow, e.clock.hour >= 6 or had_prev
    if use_real:
        bot.draw = lambda *a, **k: b"PNG"
print(f"повідомлень оброблено: {total}")
print("OK" if not fails else f"ПОМИЛКИ: {len(fails)}: {fails[:8]}")
sys.exit(1 if fails else 0)
