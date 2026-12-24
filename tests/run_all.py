#!/usr/bin/env python3
"""Усі тести бота одним запуском: python3 tests/run_all.py [--fast]. Друкує по рядку на набір і підсумок."""
import os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
FAST = "--fast" in sys.argv
SUITES = [
    ("тексти повідомлень", "t_messages.py", []),
    ("зміни графіка", "t_changes.py", []),
    ("цикл роботи, збої, блокування", "t_runs.py", []),
    ("меню, відписка, видалення", "t_manage.py", []),
    ("підписка нових людей", "t_subs.py", []),
    ("панель адміна", "t_admin.py", []),
    ("кілька груп", "t_multi.py", []),
    ("повідомлення по групах", "t_pergroup.py", []),
    ("розблокування", "t_unblock.py", []),
    ("швидкість і запит до Telegram", "t_speed.py", []),
    ("котра година, обіцянки, стійкість", "t_time.py", []),
    ("виправлення після рев'ю", "t_review.py", []),
    ("випадкові сценарії", "t_fuzz.py", ["30" if FAST else "150", "0"]),
]
bad = 0
for name, file, args in SUITES:
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.join(HERE, file), *args], capture_output=True, text=True, timeout=600)
    ok = r.returncode == 0
    print(f"{'✓' if ok else '✗'} {name} ({time.time() - t0:.1f} с)")
    if not ok:
        bad += 1
        print("\n".join((r.stdout + r.stderr).strip().splitlines()[-12:]))
print("УСЕ ОК" if not bad else f"ЗБОЇВ: {bad} із {len(SUITES)}")
sys.exit(1 if bad else 0)
