"""Пише в Telegram-групу, коли змінюється графік відключень Львівобленерго."""
import base64
import hashlib
import html
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

API = "https://api.loe.lviv.ua/api/menus?page=1&type=photo-grafic"
SITE = "https://poweron.loe.lviv.ua/"
STATE = "state.json"
SUBS = "subs.dat"  # підписники: зашифровано, бо репозиторій публічний
GROUPS = ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2"]
MAX_SUBS, MAX_PENDING, WEEK = 60, 20, 7 * 24 * 3600
INFO = (
    "Я надсилаю графік відключень світла лише для Львова (за графіком Львівобленерго). Якщо ти з іншого міста, я тобі не підійду.\n\n"
    "Як це працює:\n"
    "• обираєш свою групу (її видно на сайті poweron.loe.lviv.ua);\n"
    "• адмін підтверджує запит, і я напишу тобі;\n"
    "• далі на кожну зміну, що ще попереду, приходить повідомлення й картинка з годинами без світла.\n\n"
    "Так виглядає повідомлення, коли графік змінився:\n"
    "🔄 Сьогодні 17.12: графік змінився\n\n"
    "Стало: 11:00–14:00\n\nНа 1 год менше без світла\n\n"
    "Було: 10:00–14:00\n\n"
    "⏱ Відповідь на запит приходить за 2–3 хвилини, а графік я перевіряю кожні 10 хвилин. З 00:00 до 06:00 я мовчу й відповім зранку.\n\n"
    "Графік зараз: /now, змінити або додати групу: /group, відписатися: /stop."
)
FULL_KEY, FAILS_KEY, FAILS_ALERT, FULL_EVERY = "_full", "_fails", 5, 9 * 60  # повна перевірка графіка раз на ~10 хв
PRESS_ONCE = "⚠️ Натисни свою групу ОДИН раз і зачекай до 3 хвилин. Я відповім сам, повторно натискати не треба."
DESCRIPTION = (
    "Графік відключень світла лише для Львова (Львівобленерго).\n\n"
    "Натисни «Розпочати» і зачекай: я відповідаю за 2–3 хвилини. З 00:00 до 06:00 я мовчу й відповім зранку."
)
DATA_KEY, OWED_KEY, LOCKED_KEY = "_data", "_owed", "_locked"  # зашифровані стани людей; кому винні обіцяний графік; список не читається
MENU, BC_MAX, BC_WAIT = 11, 3000, 3600  # версія меню; найдовший текст розсилки; скільки чекаємо на нього (секунди)
NO_TODAY = "Графіка на сьогодні на сайті поки немає. Напишу, щойно з'явиться."
COMMANDS = [("start", "Почати й обрати групу"), ("now", "Графік зараз"), ("help", "Як це працює"), ("group", "Змінити або додати групу"), ("stop", "Відписатися від сповіщень")]


def fetch():
    req = urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/ld+json"})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:  # зокрема обірвана відповідь (IncompleteRead)
            if attempt == 2:
                raise
            time.sleep(5)


def texts(node):
    """Усі HTML-тексти графіків, де б вони не лежали у відповіді."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("rawHtml", "rawMobileHtml") and isinstance(value, str):
                yield value
            else:
                yield from texts(value)
    elif isinstance(node, list):
        for item in node:
            yield from texts(item)


def cancellations(node):
    """Скасування графіка на день, яке сайт інколи публікує лише в полі description, без самого графіка."""
    if isinstance(node, dict):
        note = node.get("description")
        if isinstance(note, str) and note.strip() and not node.get("rawHtml") and not node.get("rawMobileHtml"):
            yield note
    for item in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
        yield from cancellations(item)


def parse_cancel(note):
    """Як parse(), але для оголошення про скасування. None, якщо є хоч якийсь сумнів (години, немає дати чи часу)."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", note)).replace("\xa0", " ")
    stamp = re.search(STAMP, text)
    rest = re.sub(STAMP, "", text)
    day = re.search(r"\d{2}\.\d{2}\.\d{4}", rest)
    cancelled = re.search(r"(?:відмін|скасов|скасув)\w*[^.]{0,60}?(?:ГПВ|графік|відключен)", rest, re.IGNORECASE)
    if not (stamp and day and cancelled) or re.search(r"\d{1,2}:\d{2}|частков|\bне\s+(?:відмін|скас)", rest, re.IGNORECASE):
        return None
    return datetime.strptime(day[0], "%d.%m.%Y").date(), moment(*stamp.groups()), {g: "Електроенергія є." for g in GROUPS}


STAMP = r"станом на\s+(\d{1,2}:\d{2})\s+(\d{2}\.\d{2}\.\d{4})"


def moment(clock, day):
    """Час «станом на»; «24:00» = початок наступної доби."""
    return datetime.strptime(day, "%d.%m.%Y") + timedelta(minutes=minutes(clock))


def careful(parser, raw):
    """Один зіпсований запис на сайті не повинен відкидати весь графік."""
    try:
        return parser(raw)
    except (ValueError, OverflowError):
        return None


def parse(raw):
    """Повертає (дата, 'станом на', {група: текст}) або None."""
    text = re.sub(r"<br\s*/?>|</p>|</div>", "\n", raw)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    day = re.search(r"відключень на\s+(\d{2}\.\d{2}\.\d{4})", text)
    groups = {
        g: " ".join(line.split())
        for g, line in re.findall(r"Група\s+(\d\.\d)\.?\s*(.*?)(?=\s*Група\s+\d\.\d|\n|$)", text)
    }
    if not day or not groups:
        return None
    stamp = re.search(STAMP, text)
    updated = moment(*stamp.groups()) if stamp else datetime.min
    return datetime.strptime(day[1], "%d.%m.%Y").date(), updated, groups


def schedules(data, today):
    """Найсвіжіший графік для сьогодні й наступних днів."""
    parsed = [p for p in [careful(parse, t) for t in texts(data)] + [careful(parse_cancel, t) for t in cancellations(data)] if p]
    if not parsed:
        raise SystemExit("Не знайшов жодного графіка: мабуть, сайт змінив формат.")
    result = {}
    for day, updated, groups in sorted(parsed, key=lambda p: (p[0], p[1])):
        if day >= today:
            # якщо в новішій версії бракує групи, беремо її з попередньої
            result[day] = (updated, {**result.get(day, (None, {}))[1], **groups})
    return result


def wanted_groups(setting):
    """'1.1=Мама, 3.2=Ми' -> {'1.1': 'Мама', '3.2': 'Ми'}; порожньо = усі групи."""
    result = {}
    for part in filter(None, (p.strip() for p in setting.split(","))):
        group, _, name = part.partition("=")
        result[group.strip()] = name.strip()
    return result


def intervals(status):
    found = re.findall(r"з\s+(\d{1,2}:\d{2})\s+до\s+(\d{1,2}:\d{2})", status)
    return [(a, "24:00" if b in ("00:00", "0:00") else b) for a, b in found]  # «до 00:00» = до кінця доби


def ahead(times, now):
    """Що ще попереду: проміжки (у хвилинах), обрізані поточним часом; now=None, якщо день ще не настав."""
    now = now or 0
    return [(max(minutes(a), now), minutes(b)) for a, b in times if minutes(b) > now]


def minutes(clock):
    hours, mins = map(int, clock.split(":"))
    return hours * 60 + mins


def duration(total):
    hours, mins = divmod(total, 60)
    return " ".join(p for p in (f"{hours} год" if hours else "", f"{mins} хв" if mins else "") if p)


PAST = "past"  # позначка вимкнення, що вже минуло


def draw(title, rows, stamp="", badge=None):
    """PNG-картка з графіком; None, якщо малювати нема чим (тоді піде лише текст)."""
    try:
        from PIL import Image, ImageDraw, ImageFont

        def font(size, bold=True):
            name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/" + name, size * 2)

        big, head, times_font, mid, small, gone = font(60), font(36), font(54), font(30, False), font(32, False), font(36, False)
    except (ImportError, OSError):
        return None
    if not rows:
        return None

    back, card, white, grey = "#0f172a", "#1e293b", "#f8fafc", "#94a3b8"
    light, dark, red = "#22c55e", "#0f172a", "#fb7185"
    heights = [270 + 108 * max(len(times) + bool(extra), 1) for _, times, _, extra in rows]
    head_height = 270 if badge else 230  # з плашкою шапка вища, щоб плашка не торкалась картки
    width, height = 1080, head_height + sum(h + 30 for h in heights) + 70
    image = Image.new("RGB", (width * 2, height * 2), back)
    d = ImageDraw.Draw(image)

    def box(x1, y1, x2, y2, radius, fill):
        d.rounded_rectangle((x1 * 2, y1 * 2, x2 * 2, y2 * 2), radius * 2, fill=fill)

    def text(x, y, value, face, fill, anchor="lm"):
        d.text((x * 2, y * 2), value, font=face, fill=fill, anchor=anchor)

    # шапка з блискавкою
    d.ellipse((100, 120, 312, 332), fill="#fbbf24")
    bolt = [(112, 72), (80, 118), (101, 118), (90, 156), (128, 104), (106, 104), (120, 72)]
    d.polygon([(px * 2, py * 2) for px, py in bolt], fill=back)
    word, _, date = title.partition(", ")
    heading = f"на {word.lower()} {date}" if date else f"на {word}"
    text(186, 88, "Графік світла", head, grey)
    text(186, 148, heading, big, white)
    if stamp:
        text(1030, 88, f"станом на {stamp}", small, grey, "rm")
    if badge:
        words, fore, fill, edge = badge
        wide = d.textlength(words, font=font(26)) / 2
        d.rounded_rectangle((186 * 2, 196 * 2, (186 + wide + 40) * 2, 240 * 2), 44, fill=fill, outline=edge, width=4)
        text(186 + 20 + wide / 2, 218, words, font(26), fore, "mm")

    top = head_height
    for (label, times, marks, extra), h in zip(rows, heights):
        box(50, top, 1030, top + h, 36, card)
        text(95, top + 62, label, head, white)

        y = top + 120
        for (start, end), mark in zip(times, marks):
            if mark == PAST:
                box(95, y, 985, y + 90, 24, "#243145")
                box(95, y, 111, y + 90, 8, "#64748b")
                text(145, y + 45, f"{start} – {end}", times_font, grey)
                text(950, y + 45, "уже минуло", gone, grey, "rm")
                y += 108
                continue
            box(95, y, 985, y + 90, 24, "#334155")
            box(95, y, 111, y + 90, 8, red)
            text(145, y + 45, f"{start} – {end}", times_font, white)
            if mark:
                name = "НОВЕ" if mark is True else mark
                wide = d.textlength(name, font=font(26)) / 2 + 32
                d.rounded_rectangle((578 * 2, (y + 25) * 2, (578 + wide) * 2, (y + 65) * 2), 40,
                                    fill="#7c2d12", outline="#fb923c", width=4)
                text(578 + wide / 2, y + 45, name, font(26), "#fed7aa", "mm")
            text(950, y + 45, duration(minutes(end) - minutes(start)), mid, "#cbd5e1", "rm")
            y += 108
        if not times and not extra:
            box(95, y, 985, y + 90, 24, "#334155")
            text(540, y + 45, "Вимкнень не планують", head, light, "mm")
            y += 108
        if extra:
            d.rounded_rectangle((95 * 2, y * 2, 985 * 2, (y + 90) * 2), 48, fill="#14532d", outline=light, width=4)
            text(540, y + 45, extra, head if d.textlength(extra, font=head) / 2 <= 850 else mid, "#86efac", "mm")
            y += 108

        # шкала доби: зелене світло, темне вимкнення
        y += 28
        bar = Image.new("RGB", (890 * 2, 46 * 2), light)
        paint = ImageDraw.Draw(bar)
        for start, end in times:
            paint.rectangle((minutes(start) * 1780 / 1440, 0, minutes(end) * 1780 / 1440, 92), fill=dark)
        mask = Image.new("L", bar.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, bar.width - 1, bar.height - 1), 46, fill=255)
        image.paste(bar, (190, y * 2), mask)
        for hour in range(0, 25, 6):
            anchor = "lm" if hour == 0 else "rm" if hour == 24 else "mm"
            text(95 + hour * 890 / 24, y + 80, f"{hour:02d}:00", small, grey, anchor)
        top += h + 30

    for x, colour, name in ((290, light, "є світло"), (590, dark, "нема світла")):
        d.rounded_rectangle((x * 2, (height - 62) * 2, (x + 30) * 2, (height - 32) * 2), 16, fill=colour, outline=light if colour == light else grey, width=4)
        text(x + 45, height - 47, name, small, grey)
    out = io.BytesIO()
    image.resize((width, height), Image.LANCZOS).save(out, "PNG")
    return out.getvalue()


BOLD, UNBOLD = "\x01", "\x02"  # позначки жирного в підписах; у Телеграм підуть як <b>…</b>


def listed(times, many, marks=None):
    """Проміжки в один рядок, а якщо їх багато, то кожен окремо; marks додає «(нове)» чи «(змінено)»."""
    words = [f"{a}–{b}" + (" (нове)" if mark is True else " (змінено)" if mark else "") for (a, b), mark in zip(times, marks or [None] * len(times))]
    return "\n" + "\n".join(words) if many else " " + ", ".join(words)


def plain(times):
    return ", ".join(f"{start}–{end}" for start, end in times)


def off_minutes(times):
    return sum(minutes(end) - minutes(start) for start, end in times)


def overlaps(first, second):
    return minutes(first[0]) < minutes(second[1]) and minutes(second[0]) < minutes(first[1])


def known(status):
    """Зрозумілий статус: години вимкнень або прямо сказано, що світло є. Усе інше (наприклад, «уточнюється») не вважаємо за «світло є».
    Якщо в тексті більше годин, ніж ми розпізнали, або проміжок задом наперед, теж вважаємо незрозумілим: краще показати текст сайту."""
    if status is None:
        return False
    found = intervals(status)
    clocks = re.findall(r"(?<![\d.:])\d{1,2}[:.]\d{2}(?![\d.:]*\d)", status)
    if len(clocks) != 2 * len(found) or status.rstrip().endswith(",") or any(minutes(a) >= minutes(b) or minutes(b) > 1440 for a, b in found):
        return False
    return bool(found) or bool(re.search(r"електроенергія\s+є|світло\s+є", status.lower()))


def actual(times, other, now):
    """Без проміжків, що вже закінчилися (крім тих, які перетинаються з ще не завершеним проміжком іншої версії)."""
    return [t for t in times if ahead([t], now) or any(overlaps(t, o) and ahead([o], now) for o in other)]


def describe(times, old_times, now=None):
    """(емодзі, підсумок, додаткові рядки, мітки годин, смуга про скасування, різниця в хвилинах).
    now: хвилини від початку доби, якщо це сьогоднішній графік (щоб не говорити про минулі години як про майбутні)."""
    over = bool(times) and not ahead(times, now)  # усі вимкнення цього дня вже позаду
    left = [t for t in times if ahead([t], now)]
    gone = [t for t in times if not ahead([t], now)]
    past = ["", f"Уже минули: {plain(gone)}"] if gone else []
    if old_times is None:
        if over:
            return "💡", "вимкнень більше не буде ✅", past, [False] * len(times), None, 0
        many = len(left) >= 3
        summary = f"світла нема{':' if many else ''}{listed(left, many)}" if times else "світло є весь день ✅"
        return "💡", summary, past, [False] * len(times), None, 0
    # різницю рахуємо без годин, що вже минули
    delta = off_minutes(actual(times, old_times, now)) - off_minutes(actual(old_times, times, now))
    change = f"на {duration(abs(delta))} {'менше' if delta < 0 else 'більше'} без світла" if delta else ""
    marks = [False if (start, end) in old_times
             else "ЗМІНЕНО" if any(overlaps((start, end), o) for o in old_times) else True
             for start, end in times]
    if not times:
        started = now is not None and any(minutes(start) < now for start, _ in old_times)
        rest = "до кінця дня світло буде!" if started else "світло буде весь день!"
        was = f"Було:{listed(old_times, len(old_times) >= 3)}"
        return "✅", f"вимкнень більше немає, {rest}", ["", was], [], "Вимкнень більше немає" if started else "Усі вимкнення скасовано", delta
    before = old_times if over else actual(old_times, times, now)
    many = max(len(left), len(before)) >= 3
    was = f"Було:{listed(before, many)}" if before else "Було: вимкнень не було" if not old_times else "Було: більше вимкнень не планували"
    cancelled = [o for o in old_times if ahead([o], now) and not any(overlaps(o, t) for t in times)]
    changed = any(mark and ahead([t], now) for t, mark in zip(times, marks))
    if cancelled and not changed:
        if len(cancelled) <= 2:
            what, banner = f"вимкнення {plain(cancelled)} скасовано", f"Скасовано {plain(cancelled)}"
        else:
            what = f"скасовано вимкнень: {len(cancelled)}"
            banner = what.capitalize()
        if over:
            return "✅", f"{what}, більше вимкнень не буде!", ["", was], marks, banner, delta
        return "✅", f"{what}!" + (f" ({change})" if change else ""), ["", f"Лишилось:{listed(left, many)}", "", was, *past], marks, banner, delta
    lines = ["", change[0].upper() + change[1:]] if change else []
    if over:
        return "✅", f"вимкнень більше не буде!\n\n{BOLD}Стало:{UNBOLD}{listed(times, many)}", [*lines, "", was], marks, None, delta
    # один проміжок замість одного: і так видно, що змінилося
    tags = None if len(left) == len(before) == 1 else [mark for t, mark in zip(times, marks) if ahead([t], now)]
    return "🔄", f"графік змінився\n\n{BOLD}Стало:{UNBOLD}{listed(left, many, tags)}", [*lines, "", was, *past], marks, None, delta


def build(found, old, wanted, today, tag=False, now=None):
    """now: хвилини від початку доби; потрібні лише для сьогоднішнього графіка."""
    messages, state = [], {}
    for day, (updated, groups) in sorted(found.items()):
        chosen = {g: groups[g] for g in (wanted or sorted(groups)) if g in groups}
        if not chosen:
            continue
        key = day.isoformat()
        state[key] = chosen
        if old.get(key) == chosen:
            continue
        clock = now if day == today else None
        date = f"{day:%d.%m}"
        when = "Сьогодні" if day == today else "Завтра" if (day - today).days == 1 else ""
        label_day = f"{when} {date}" if when else date
        stamp = ""
        if updated != datetime.min:
            stamp = f"{updated:%H:%M}" if updated.date() == today else f"{updated:%H:%M %d.%m}"
        entries, rows, notes = [], [], []
        for group, status in chosen.items():
            if key in old and old[key].get(group) == status and len(chosen) > 1:
                continue
            label = wanted.get(group) or f"Група {group}"
            if not known(status):
                notes.append(f"❗ {label}: {status}")  # на картинці цього немає, тож лишаємо в підписі
                continue
            times = intervals(status)
            before = old.get(key, {}).get(group)
            old_times = intervals(before) if key in old and known(before) else None
            if old_times is not None and (times == old_times or ahead(times, clock) == ahead(old_times, clock)):
                continue  # змінився лише службовий текст на сайті або години, що вже минули: людині нічого не надсилаємо
            icon, summary, extras, marks, banner, delta = describe(times, old_times, clock)
            entries.append((label, bool(wanted.get(group)), icon, summary, extras, delta))
            # на картинці вимкнення, що вже минули, бліді
            shown = [PAST if clock is not None and minutes(end) <= clock else mark for (_, end), mark in zip(times, marks)]
            rows.append((label, times, shown, banner))
        if not entries and not notes:
            continue
        if len(entries) == 1 and not entries[0][1]:
            lab, _, icon, summary, extras, _ = entries[0]
            lines = [f"{icon} {lab + ' · ' if tag else ''}{label_day}: {summary}", *extras]
        else:
            lines = [f"{'🔄' if key in old else '💡'} {label_day}"]
            for label, _, _, summary, extras, _ in entries:
                lines += [f"{label}: {summary}", *extras]
        lines += notes
        badge = None
        if len(entries) == 1 and key in old and entries[0][5] and ahead(rows[0][1], clock):  # без плашки, коли вимкнень уже не буде
            delta = entries[0][5]
            colours = ("#86efac", "#14532d", "#22c55e") if delta < 0 else ("#fecaca", "#7f1d1d", "#fb7185")
            badge = (f"на {duration(abs(delta))} {'менше' if delta < 0 else 'більше'} без світла", *colours)
        title = f"{when}, {date}" if when else date
        reason = "❓ Чому немає світла:" if any(ahead(times, clock) for _, times, _, _ in rows) else "🔗 Графік на сайті:"
        messages.append(("\n".join(lines + ["", reason, SITE]), (title, rows, stamp, badge)))
    return messages, state


def glist(info):
    """Групи підписника: стара форма (рядок) або список із двох."""
    g = info.get("g")
    return [g] if isinstance(g, str) else [x for x in (g or []) if x in GROUPS][:2]


def gtext(info, plus=False):
    groups = glist(info)
    return ("групи " + (" + " if plus else ", ").join(groups)) if len(groups) > 1 else f"група {groups[0]}"


def build_parts(found, previous, wanted, today, now=None):
    """Окремі одиниці розсилки (група × день): кожна має свої повідомлення й свій новий стан.
    Особистий отримувач із кількома групами: окреме повідомлення й картинка на кожну групу."""
    per_group = len(wanted) >= 2 and not any(wanted.values())
    units = []
    for part in ([{g: ""} for g in wanted] if per_group else [wanted]):
        for day in sorted(found):
            units.append(build({day: found[day]}, only(previous, part), part, today, tag=per_group, now=now))
    return units


def build_for(found, previous, wanted, today, now=None):
    messages, state = [], {}
    for part, new in build_parts(found, previous, wanted, today, now):
        messages += part
        for day, groups in new.items():
            state.setdefault(day, {}).update(groups)
    return messages, state


def carry(previous, wanted, today):
    """Старий стан майбутніх днів лише для груп отримувача: день, що зник із сайту на мить, не забуваємо."""
    keep = {}
    for day, groups in previous.items():
        if day >= today.isoformat():
            chosen = {g: v for g, v in groups.items() if not wanted or g in wanted}
            if chosen:
                keep[day] = chosen
    return keep


def recipients(env, subs=None):
    """{chat_id: {група: ім'я}}. Спільний чат: CHAT_ID + GROUPS; особисті: CHATS='3.2=111, 4.1=222'; плюс підписники."""
    result = {}
    for chat, info in (subs or {}).items():
        for g in glist(info):
            result.setdefault(chat, {})[g] = ""
    if env.get("CHAT_ID"):
        result[env["CHAT_ID"].strip()] = wanted_groups(env.get("GROUPS", ""))
    for group, chat in wanted_pairs(env.get("CHATS", "")):
        result.setdefault(chat, {})[group] = ""
    return result


def wanted_pairs(setting):
    for part in filter(None, (p.strip() for p in setting.split(","))):
        group, _, chat = part.partition("=")
        yield group.strip(), chat.strip()


def only(state, wanted):
    """Попередній стан лише для груп цього отримувача (порожньо в wanted = усі)."""
    result = {}
    for day, groups in state.items():
        chosen = {g: v for g, v in groups.items() if not wanted or g in wanted}
        if chosen:
            result[day] = chosen
    return result


def request_for(chat_id, text, picture):
    base = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/"
    if not picture:
        text = text.replace(BOLD, "").replace(UNBOLD, "")
        return urllib.request.Request(base + "sendMessage", urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode())
    edge = "svitlo-boundary-7f3a9c"
    body = b"".join(
        f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in (("chat_id", chat_id), ("parse_mode", "HTML"),
                            ("caption", html.escape(text, quote=False).replace(BOLD, "<b>").replace(UNBOLD, "</b>")))
    )
    body += (f'--{edge}\r\nContent-Disposition: form-data; name="photo"; filename="svitlo.png"\r\n'
             "Content-Type: image/png\r\n\r\n").encode() + picture + f"\r\n--{edge}--\r\n".encode()
    return urllib.request.Request(base + "sendPhoto", body, {"Content-Type": f"multipart/form-data; boundary={edge}"})


def send(chat_id, text, picture=None):
    request = request_for(chat_id, text, picture)
    for attempt in (1, 2):  # більше не варто: якщо Telegram відповів запізно, людина отримає копії
        try:
            urllib.request.urlopen(request, timeout=30).close()
            return
        except urllib.error.HTTPError:
            raise  # Telegram відмовив: повтор не допоможе
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5)


def vault(secret=None):
    """Шафа під ключем: окремий секрет SUBS_KEY, а поки його немає, токен бота."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        return None
    secret = secret or os.environ.get("SUBS_KEY") or os.environ.get("BOT_TOKEN", "")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(f"subs:{secret}".encode()).digest()))


def unlock(raw):
    """(дані, чи відкрили старим ключем). Після появи SUBS_KEY старі файли ще зашифровані токеном."""
    try:
        return json.loads(vault().decrypt(raw)), False
    except Exception:
        if not os.environ.get("SUBS_KEY"):
            raise
        return json.loads(vault(os.environ.get("BOT_TOKEN", "")).decrypt(raw)), True


def load_state():
    """Що кому вже надіслано. Репозиторій публічний, тому стани людей зашифровані; старий відкритий формат теж читаємо."""
    try:
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
    except FileNotFoundError:
        return {}
    raw = state.pop(DATA_KEY, None)
    if raw:
        try:
            state.update(unlock(raw.encode())[0])
        except Exception:
            print("Не вдалося розшифрувати стан: графік надійде всім ще раз.")
    return state


def save_state(state):
    box = vault()
    if box:
        shown = {k: v for k, v in state.items() if k in (FULL_KEY, FAILS_KEY, LOCKED_KEY)}
        hidden = {k: v for k, v in state.items() if k not in shown}
        state = {**shown, DATA_KEY: box.encrypt(json.dumps(hidden, ensure_ascii=False).encode()).decode()}
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def load_subs():
    """Список підписників; None, якщо файл є, але прочитати його не вдалося (тоді його не чіпаємо)."""
    empty = {"subs": {}, "pending": {}, "denied": {}}
    try:
        with open(SUBS, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return empty
    if vault() is None:
        print("Немає пакета cryptography: підписники недоступні.")
        return None
    try:
        found, stale = unlock(raw)
        data = {**empty, **found}
        if stale:
            save_subs(data)  # перешифровуємо новим ключем
        return data
    except Exception:
        print("Не вдалося розшифрувати subs.dat (чи не змінювали токен бота?).")
        return None


def save_subs(data):
    with open(SUBS, "wb") as f:
        f.write(vault().encrypt(json.dumps(data, ensure_ascii=False).encode()))


def call(method, **params):
    url = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/{method}"
    body = urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in params.items()}).encode()
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, body), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError:
            raise
        except OSError:
            if attempt == 3:
                raise
            time.sleep(3 * attempt)


def quietly(method, **params):
    """Відповідь людині: збій (наприклад, вона заблокувала бота) не повинен зупиняти решту."""
    try:
        return call(method, **params)
    except (urllib.error.HTTPError, OSError) as error:
        print(f"Telegram {method}: {error}")


def groups_keyboard():
    rows = [GROUPS[i:i + 4] for i in range(0, len(GROUPS), 4)]
    return {"inline_keyboard": [[{"text": g, "callback_data": f"g:{g}"} for g in row] for row in rows]}


def pick_keyboard(chosen):
    rows = [GROUPS[i:i + 4] for i in range(0, len(GROUPS), 4)]
    keys = [[{"text": ("✅ " + g) if g in chosen else g, "callback_data": f"t:{g}"} for g in row] for row in rows]
    return {"inline_keyboard": keys + [[{"text": "Готово", "callback_data": "d:ok"}]]}


def pick_text(chosen, note="", saved=None):
    """saved: що збережено зараз; якщо вибір інший, прямо кажемо, що він ще не збережений."""
    if saved is None or set(saved) == set(chosen):
        head = f"Твої групи: {', '.join(chosen)}"
    else:
        head = f"Обрано, ще НЕ збережено: {', '.join(chosen)}\n👉 Натисни «Готово», щоб зберегти."
    return (f"{head}\nМожна обрати максимум 2 групи.\n\n• Щоб додати групу, натисни її.\n• Щоб прибрати, натисни групу з ✅.\n• Потім натисни «Готово».\n\n"
            "⏱ Галочки змінюються не одразу, а за 2–3 хвилини після натискання.\n\nГрафік зараз: /now, відписатися: /stop."
            + (f"\n\n{note}" if note else ""))


def person_name(user):
    name = " ".join(p for p in (user.get("first_name"), user.get("last_name")) if p)
    return "".join(ch for ch in name if ch.isprintable())[:40] or "без імені"


def render_list(subs):
    """Один нумерований список підписників із кнопками видалення за номером."""
    items = list(subs.items())[:MAX_SUBS]
    if not items:
        return "Підписників поки немає.", None
    lines = [f"{i}. {info['n']}, {gtext(info, True)}" for i, (_, info) in enumerate(items, 1)]
    buttons = [{"text": f"✖ {i}", "callback_data": f"rq:{chat}"} for i, (chat, _) in enumerate(items, 1)]
    rows = [buttons[i:i + 6] for i in range(0, len(buttons), 6)]
    return f"👥 Підписники ({len(items)})\n\n" + "\n".join(lines), {"inline_keyboard": rows}


def panel(data):
    keys = [[{"text": "👥 Список", "callback_data": "ad:list"}, {"text": "📣 Усім", "callback_data": "ad:bc"}]]
    if data["pending"]:
        keys.append([{"text": f"📥 Запити ({len(data['pending'])})", "callback_data": "ad:req"}])
    if data["denied"]:
        keys.append([{"text": f"🔓 Розблокувати відхилених ({len(data['denied'])})", "callback_data": "ad:unb"}])
    return (f"🛠 Панель адміна\n\nПідписників: {len(data['subs'])} · Запитів: {len(data['pending'])} · Відхилених: {len(data['denied'])}",
            {"inline_keyboard": keys})


def ask_admin(admin, who, info):
    quietly("sendMessage", chat_id=admin, text=f"Новий запит: {info['n']}, група {info['g']}. Додати?",
            reply_markup={"inline_keyboard": [[{"text": "✅ Так", "callback_data": f"ok:{who}"},
                                               {"text": "❌ Ні", "callback_data": f"no:{who}"}]]})


def refuse(data, who):
    """Відхиленій людині відповідаємо один раз, щоб вона не писала в порожнечу, а бота не можна було засипати."""
    told = data.setdefault("told", {})
    if who not in told:
        until = datetime.fromtimestamp(data["denied"][who] + WEEK, ZoneInfo("Europe/Kyiv"))
        told[who] = data["denied"][who]
        quietly("sendMessage", chat_id=who, text=f"Адмін не підтвердив запит. Спробувати знову можна після {until:%d.%m}.")


def resend(data, who, groups):
    """Цій людині щойно пообіцяли графік: надіслати його, навіть якщо ці групи вона вже отримувала раніше."""
    data.setdefault("fresh", {}).setdefault(who, []).extend(groups)


def on_button(cb, admin, data, now):
    who = str(cb["from"]["id"])
    kind, _, value = (cb.get("data") or "").partition(":")
    message = cb.get("message") or {}
    private = (message.get("chat") or {}).get("type") == "private"
    quietly("answerCallbackQuery", callback_query_id=cb["id"])
    subs, pending, denied = data["subs"], data["pending"], data["denied"]

    def edit(text, markup=None):
        extra = {"reply_markup": markup} if markup else {}
        quietly("editMessageText", chat_id=message["chat"]["id"], message_id=message["message_id"], text=text, **extra)

    if kind in ("t", "d") and private and who in subs:
        sel = data.setdefault("sel", {})
        cur = [g for g in (sel.get(who) or glist(subs[who])) if g in GROUPS][:2]
        if kind == "t" and value in GROUPS:
            note = ""
            if value in cur:
                if len(cur) > 1:
                    cur.remove(value)
                else:
                    note = "⚠️ Потрібна хоча б одна група."
            elif len(cur) < 2:
                cur.append(value)
            else:
                note = "⚠️ Максимум 2 групи. Спершу прибери одну."
            sel[who] = cur
            edit(pick_text(cur, note, glist(subs[who])), pick_keyboard(cur))
        elif kind == "d" and cur:
            sel.pop(who, None)
            had = glist(subs[who])
            added = [g for g in cur if g not in had]
            subs[who]["g"] = cur[0] if len(cur) == 1 else cur
            if added:
                resend(data, who, added)
                after = f"Графік групи {added[0]} надішлю наступним повідомленням." if len(added) == 1 else "Графіки надішлю наступними повідомленнями."
            else:
                after = "Напишу, щойно графік зміниться."
            edit(f"✔ {'Збережено' if set(cur) != set(had) else 'Без змін'}: {gtext(subs[who])}. {after}")
        return

    if kind == "g" and value in GROUPS and private:
        name = person_name(cb["from"])
        if who in subs and len(glist(subs[who])) > 1:
            # стара кнопка з привітання: не затираємо дві групи однією, а показуємо вибір
            current = glist(subs[who])
            data.setdefault("sel", {}).pop(who, None)
            quietly("sendMessage", chat_id=who, text=pick_text(current), reply_markup=pick_keyboard(current))
        elif who in subs and glist(subs[who]) == [value]:
            quietly("sendMessage", chat_id=who, text=f"У тебе вже обрана група {value}. Напишу, щойно графік зміниться.")
        elif who in subs:
            subs[who] = {"g": value, "n": name}
            resend(data, who, [value])
            quietly("sendMessage", chat_id=who, text=f"✅ Готово, тепер твоя група {value}. Поточний графік надішлю наступним повідомленням.")
        elif who == admin:
            subs[who] = {"g": value, "n": name}
            resend(data, who, [value])
            quietly("sendMessage", chat_id=who, text=f"✅ Додано: група {value}. Поточний графік надішлю наступним повідомленням.")
        elif now - denied.get(who, 0) < WEEK:
            refuse(data, who)
        elif who in pending:
            pending[who].update(g=value, n=name)
            quietly("sendMessage", chat_id=who, text="Запит уже надіслано, зачекай на підтвердження.")
        elif len(pending) >= MAX_PENDING or len(subs) >= MAX_SUBS:
            quietly("sendMessage", chat_id=who, text="Зараз прийняти запит не можу, спробуй пізніше.")
        else:
            pending[who] = {"g": value, "n": name, "t": now}
            quietly("sendMessage", chat_id=who, text="Запит надіслано адміну. Коли він підтвердить, я напишу сюди за 2–3 хвилини (з 00:00 до 06:00 я мовчу й відповім зранку).")
            ask_admin(admin, who, pending[who])
        return

    if who == admin and private and kind == "ad":
        if value == "list":
            text, markup = render_list(subs)
            quietly("sendMessage", chat_id=admin, text=text, **({"reply_markup": markup} if markup else {}))
        elif value == "unb":
            count = len(denied)
            for person in denied:
                quietly("sendMessage", chat_id=person, text="Адмін дозволив спробувати ще раз. Натисни /start і обери групу.")
            denied.clear()
            data.pop("told", None)
            quietly("sendMessage", chat_id=admin, text=f"🔓 Розблоковано: {count}. Вони можуть знову обрати групу, а ти підтвердиш запит." if count else "Відхилених немає.")
        elif value == "req":
            for person, info in pending.items():
                ask_admin(admin, person, info)
            if not pending:
                quietly("sendMessage", chat_id=admin, text="Запитів немає.")
        elif value == "bc":
            data["await"], data["await_t"] = "bc", now
            quietly("sendMessage", chat_id=admin, text="📣 Напиши текст, який надіслати всім підписникам (або «скасувати»).")
        return
    if who == admin and private and kind == "bc":
        answer, _, number = value.partition(":")
        draft = data.get("draft")
        if not isinstance(draft, dict) or str(draft["id"]) != number:
            edit("Ця кнопка від старого тексту, нікому нічого не надіслано.")
            return
        data.pop("draft")
        data["await"] = None
        if answer == "yes":
            missed = [info["n"] for chat_id, info in list(subs.items())[:MAX_SUBS] if not quietly("sendMessage", chat_id=chat_id, text=draft["t"])]
            edit(f"✅ Надіслано: {len(subs) - len(missed)} з {len(subs)}" + (f"\nНе отримали: {', '.join(missed)}" if missed else ""))
        else:
            edit("❌ Скасовано.")
        return
    if kind not in ("ok", "no", "rm", "rq", "rb") or who != admin or not value.isdigit():
        return  # керувати може лише адмін
    if kind == "ok":
        if value in pending and value not in subs and len(subs) >= MAX_SUBS:
            quietly("sendMessage", chat_id=admin, text=f"Місця немає: уже {MAX_SUBS} підписників. Запит лишився, його видно в /admin → «Запити».")
            return
        found = pending.pop(value, None)
        if not found:
            edit("Цей запит уже оброблено, або він застарів.")
            return
        subs[value] = {"g": found["g"], "n": found["n"]}
        resend(data, value, [found["g"]])
        quietly("sendMessage", chat_id=value, text="✅ Тебе додано! Поточний графік надішлю наступним повідомленням, далі — на кожну зміну. Змінити групу чи відписатися можна в меню зліва від рядка вводу (або командами /group і /stop). Графік зараз: /now.\n\nЯкщо є ще одна адреса, додай другу групу: меню → «Змінити або додати групу» (або /group).\n\n💡 Щоб чат не засмічувався, увімкни автовидалення: назва чату → ⋯ → «Автовидалення» (краще 1 тиждень: за 1 день графік на завтра може зникнути ще до вимкнення).")
        edit(f"✅ Додано: {found['n']}, група {found['g']}")
    elif kind == "no":
        found = pending.pop(value, None)
        if found:
            denied[value] = now
            quietly("sendMessage", chat_id=value, text="Адмін не підтвердив запит. Спробувати знову можна через 7 днів.")
        edit(f"❌ Відхилено: {found['n']}" if found else "Запит уже оброблено.")
    elif kind == "rq":
        found = subs.get(value)
        if found:
            edit(f"Видалити {found['n']} ({gtext(found)})?\n\nЛюдина отримає повідомлення, що її відписано.",
                 {"inline_keyboard": [[{"text": "🗑 Так, видалити", "callback_data": f"rm:{value}"},
                                       {"text": "↩ Не видаляти", "callback_data": "rb:0"}]]})
        else:
            text, markup = render_list(subs)
            edit("Вже видалено.\n\n" + text, markup)
    elif kind == "rb":
        text, markup = render_list(subs)
        edit(text, markup)
    else:
        found = subs.pop(value, None)
        if found:
            quietly("sendMessage", chat_id=value, text="Тебе відписано. Щоб підписатися знову, натисни /start",
                    reply_markup={"remove_keyboard": True})
        text, markup = render_list(subs)
        edit((f"🗑 Видалено: {found['n']}\n\n" if found else "Вже видалено.\n\n") + text, markup)


def on_message(msg, admin, data, now, seen):
    sender, chat = msg.get("from") or {}, msg.get("chat") or {}
    if chat.get("type") != "private" or not sender.get("id"):
        return
    who = str(sender["id"])
    text_in = (msg.get("text") or "").strip()
    if who == admin and data.get("await") == "bc" and now - data.get("await_t", now) > BC_WAIT:
        data["await"] = None  # про розсилку давно забули: це вже звичайне повідомлення
    if who == admin and data.get("await") == "bc":
        if len(text_in) > BC_MAX and not text_in.startswith("/"):
            quietly("sendMessage", chat_id=admin, text=f"Текст задовгий: {len(text_in)} символів, а можна до {BC_MAX}. Надішли коротший (або «скасувати»).")
            return
        data["await"] = None
        if text_in and not text_in.startswith("/") and text_in.lower() != "скасувати":
            data["drafts"] = data.get("drafts", 0) + 1
            data["draft"] = {"t": text_in, "id": data["drafts"]}
            quietly("sendMessage", chat_id=admin, text=f"Надіслати цей текст підписникам ({len(data['subs'])})?\n\n«{text_in}»",
                    reply_markup={"inline_keyboard": [[{"text": "✅ Надіслати", "callback_data": f"bc:yes:{data['drafts']}"},
                                                       {"text": "❌ Скасувати", "callback_data": f"bc:no:{data['drafts']}"}]]})
            return
        if text_in.lower() == "скасувати":
            quietly("sendMessage", chat_id=admin, text="❌ Скасовано.")
            return
    words = (msg.get("text") or "").split()
    command = words[0].split("@")[0].lower() if words else ""
    said = (msg.get("text") or "").lower()
    short = re.sub(r"[^\w\s]", " ", said).split()
    unsub = any(w.startswith("відпи") for w in short) and not {"як", "не"} & set(short) and len(short) <= 6
    stopword = short in (["стоп"], ["stop"], ["стоп", "бот"], ["стоп", "розсилка"]) and "-" not in said
    leave = re.search(r"не хочу (більше )?(отримувати|повідомлення|бот)", " ".join(short))
    if command != "/stop" and short and "як" not in short and (stopword or unsub or short == ["не", "хочу"] or leave):
        command = "/stop"  # лише чітка відписка, а не будь-яка фраза зі словом «стоп» чи «не хочу»
    elif "відпис" in said and "як" in short:
        command = "/help"
    elif who == admin and said.startswith("список"):
        command = "/list"
    elif who == admin and said.startswith(("адмін", "панель")):
        command = "/admin"
    # одна відповідь на людину за запуск, щоб не можна було засипати бота; відписку виконуємо завжди
    turn = f"{who}:stop" if command == "/stop" else who
    if who != (admin or "") and turn in seen:
        return
    seen.add(turn)
    subs, pending, denied = data["subs"], data["pending"], data["denied"]
    if command == "/stop":
        left = subs.pop(who, None)
        data.setdefault("sel", {}).pop(who, None)
        asked = pending.pop(who, None)
        if who != admin:
            seen.add(who)  # після відписки в цьому ж запуску вже нічого не пропонуємо
        if left and who != admin:
            quietly("sendMessage", chat_id=admin, text=f"ℹ️ Користувач {left['n']} ({gtext(left)}) відписався від бота.")
        again = "" if now - denied.get(who, 0) < WEEK else " Щоб підписатися знову, натисни /start" + (" (адмін ще раз підтвердить)." if who != admin else ".")
        done = "Відписано, більше нічого не надсилатиму." if left else "Запит скасовано." if asked else "Ти зараз не підписаний."
        quietly("sendMessage", chat_id=who, text=done + again,
                reply_markup={"remove_keyboard": True})
    elif command == "/admin" and who == admin:
        text, markup = panel(data)
        quietly("sendMessage", chat_id=admin, text=text, reply_markup=markup)
    elif command == "/list" and who == admin:
        text, markup = render_list(subs)
        quietly("sendMessage", chat_id=admin, text=text, **({"reply_markup": markup} if markup else {}))
    elif who != admin and now - denied.get(who, 0) < WEEK:
        refuse(data, who)
    elif command == "/help" or any(w in said for w in ("допомог", "як це працює")):
        quietly("sendMessage", chat_id=who, text=INFO)
    elif who in subs and (command == "/now" or any(w.startswith("графік") for w in short)):
        resend(data, who, glist(subs[who]))  # графік прийде в цьому ж запуску
    elif who in subs:
        current = glist(subs[who])
        data.setdefault("sel", {}).pop(who, None)
        quietly("sendMessage", chat_id=who, text=pick_text(current), reply_markup=pick_keyboard(current))
    elif who in pending:
        quietly("sendMessage", chat_id=who, text="Запит уже надіслано, зачекай на підтвердження.")
    else:
        quietly("sendMessage", chat_id=who,
                text=f"👋 Привіт!\n\n{INFO}\n\n<b>{PRESS_ONCE}</b>\n\n<b>Обери свою групу:</b>",
                parse_mode="HTML", reply_markup=groups_keyboard())


def manage(env, now=None):
    """Обробляє нових підписників (/start, вибір групи, підтвердження адміном).
    Повертає {людина: [групи]}, кому щойно пообіцяли графік."""
    admin = env.get("ADMIN", "").strip()
    if not admin.isdigit():
        return {}
    if vault() is None:
        print("Немає пакета cryptography: підписки вимкнено.")
        return {}
    data = load_subs()
    if data is None:
        return {}
    now = int(now if now is not None else time.time())
    before = json.dumps(data, sort_keys=True)
    data["sel"] = {k: v for k, v in data.get("sel", {}).items() if k in data["subs"]}
    for who, info in data["pending"].items():
        if now - info.get("t", 0) >= WEEK:
            quietly("sendMessage", chat_id=who, text="Адмін не відповів на запит за 7 днів. Щоб надіслати його ще раз, натисни /start")
    for table in ("pending", "denied"):
        data[table] = {k: v for k, v in data[table].items() if now - (v if table == "denied" else v.get("t", 0)) < WEEK}
    data["told"] = {k: v for k, v in data.get("told", {}).items() if data["denied"].get(k) == v}
    if data.get("menu") != MENU:
        commands = [{"command": c, "description": d} for c, d in COMMANDS]
        for extra in ({}, {"language_code": "uk"}):
            quietly("setMyCommands", commands=commands, **extra)
            quietly("setMyDescription", description=DESCRIPTION, **extra)
            quietly("setMyShortDescription", short_description="Графік відключень світла у Львові", **extra)
        quietly("setMyCommands", commands=commands + [{"command": "admin", "description": "Панель адміна"}, {"command": "list", "description": "Список підписників"}],
                scope={"type": "chat", "chat_id": int(admin)})
        data["menu"] = MENU
    updates = call("getUpdates", allowed_updates=["message", "callback_query"], timeout=0).get("result", [])
    seen = set()
    for update in updates:
        try:
            if "callback_query" in update:
                on_button(update["callback_query"], admin, data, now)
            elif "message" in update:
                on_message(update["message"], admin, data, now, seen)
        except Exception as error:  # одне дивне повідомлення не повинне зупиняти решту
            print(f"Пропускаю повідомлення: {type(error).__name__}")
    fresh = data.pop("fresh", {})
    if json.dumps(data, sort_keys=True) != before:
        save_subs(data)
    if updates:
        call("getUpdates", offset=updates[-1]["update_id"] + 1, limit=1, timeout=0)  # підтверджуємо прочитане
    return fresh


def key_for(chat_id):
    """Відбиток отримувача: репозиторій публічний, тому ID у state.json не пишемо."""
    return hashlib.sha256(f"{os.getenv('BOT_TOKEN', '')}:{chat_id}".encode()).hexdigest()[:16]


def picture(card):
    """Картинка або None: якщо намалювати не вийшло, людина отримає хоча б текст."""
    try:
        return draw(*card)
    except Exception as error:
        print(f"Картинка: збій {type(error).__name__}")
        return None


def main():
    now = datetime.now(ZoneInfo("Europe/Kyiv"))
    if now.hour < 6:
        # Тиха година: нічого не шлемо й не запам'ятовуємо, о 06:00 прийде свіжий графік.
        print("Тиха година (00:00-06:00), нічого не надсилаю.")
        return
    today = now.date()
    fresh = {}
    try:
        fresh = manage(os.environ) or {}
    except Exception as error:  # підписки не повинні ламати розсилку графіків
        print(f"Підписки: збій {type(error).__name__}")
    old = load_state()
    admin = os.environ.get("ADMIN", "").strip()
    owed = dict(old.pop(OWED_KEY, {}))  # кому обіцяли графік, але ще не змогли надіслати
    for who, groups in fresh.items():  # забуваємо надіслане для щойно обраних груп, щоб графік прийшов, як обіцяно
        key = key_for(who)
        owed[key] = sorted({*owed.get(key, []), *groups})
        if key in old:
            old[key] = {day: {g: v for g, v in kept.items() if g not in groups} for day, kept in old[key].items()}
    was_locked = bool(old.get(LOCKED_KEY))
    data = load_subs()
    if data is None and not old.get(LOCKED_KEY) and admin.isdigit():
        quietly("sendMessage", chat_id=admin, text="⚠️ Не можу прочитати список підписників (чи не змінювали токен бота або SUBS_KEY?). Поки що підписники нічого не отримують. Поверни старий ключ або видали subs.dat, і люди підпишуться знову.")
        old[LOCKED_KEY] = True
    elif data is not None:
        old.pop(LOCKED_KEY, None)
    people = recipients(os.environ, (data or {}).get("subs"))
    owed = {k: v for k, v in owed.items() if k in map(key_for, people)}
    if not people:
        if data is None:
            save_state(old)
            print("Список підписників не читається, надсилати нікому.")
            return
        raise SystemExit("Немає отримувачів: ще ніхто не підписаний.")
    try:
        last_full = datetime.fromisoformat(old.get(FULL_KEY, ""))
    except (TypeError, ValueError):
        last_full = None
    full = last_full is None or (now - last_full).total_seconds() >= FULL_EVERY
    if full:
        targets = people
    else:
        # Швидкий запуск (раз на 2 хв): лише нові люди чи нова група, графік для решти чекає повної перевірки.
        targets = {c: w for c, w in people.items() if key_for(c) in owed or key_for(c) not in old}
        if not targets:
            print("Швидкий запуск: нових людей немає.")
            if bool(old.get(LOCKED_KEY)) != was_locked:
                save_state(old)
            return
    try:
        found = schedules(fetch(), today)
    except (Exception, SystemExit) as error:
        # Сайт не відповів (або змінив формат): запуск не червоний, але рахуємо збої й після кількох підряд пишемо адміну.
        fails = int(old.get(FAILS_KEY, 0)) + 1
        print(f"Сайт недоступний (збій {fails}): {type(error).__name__}")
        if fails == FAILS_ALERT and admin.isdigit():
            quietly("sendMessage", chat_id=admin, text="⚠️ Сайт Львівобленерго вже кілька перевірок поспіль не відповідає (або змінив формат). Графіки не оновлюю, поки він не запрацює.")
        for who in fresh:
            quietly("sendMessage", chat_id=who, text="Сайт Львівобленерго зараз не відповідає. Надішлю графік, щойно він запрацює.")
        save_state({**old, FAILS_KEY: fails, OWED_KEY: owed})
        return
    if int(old.get(FAILS_KEY, 0)) >= FAILS_ALERT and admin.isdigit():
        quietly("sendMessage", chat_id=admin, text="✅ Сайт Львівобленерго знову відповідає.")
    state, pictures, blocked = ({k: v for k, v in old.items() if k != FAILS_KEY} if not full else {k: v for k, v in old.items() if k == LOCKED_KEY}), {}, []
    for number, (chat_id, wanted) in enumerate(targets.items(), 1):
        key = key_for(chat_id)
        previous = old.get(key, {})
        new, sent = carry(previous, wanted, today), 0
        try:
            for messages, part in build_parts(found, previous, wanted, today, now.hour * 60 + now.minute):
                for caption, card in messages:
                    shot = json.dumps(card, ensure_ascii=False)
                    if shot not in pictures:  # однакову картинку для групи малюємо один раз
                        pictures[shot] = picture(card)
                    send(chat_id, caption, pictures[shot])
                    sent += 1
                # Стан запам'ятовуємо по одиницях: що вже надіслано, вдруге не шлемо, навіть якщо далі збій.
                for day, groups in part.items():
                    new.setdefault(day, {}).update(groups)
            if any(g in wanted and g not in found.get(today, (None, {}))[1] for g in owed.get(key, [])):
                send(chat_id, NO_TODAY)
            owed.pop(key, None)
        except urllib.error.HTTPError as error:
            if error.code == 403:  # людина заблокувала бота
                blocked.append(chat_id)
                owed.pop(key, None)
                print(f"Отримувач {number} з {len(targets)}: бота заблоковано")
                continue
            print(f"Отримувач {number} з {len(targets)}: Telegram {error.code}, спробуємо ще раз пізніше")
        except OSError as error:
            print(f"Отримувач {number} з {len(targets)}: не вдалося надіслати: {error}")
        except Exception as error:  # збій на одній людині не зупиняє решту
            print(f"Отримувач {number} з {len(targets)}: збій {type(error).__name__}")
        else:
            print(f"Отримувач {number} з {len(targets)}: надіслано {sent}")
        state[key] = new
    if full:
        state[FULL_KEY] = now.isoformat()
    else:
        state[FULL_KEY] = old.get(FULL_KEY, "")
    if owed:
        state[OWED_KEY] = owed
    save_state(state)
    if blocked:
        drop_blocked(blocked, admin)


def drop_blocked(blocked, admin):
    """Хто заблокував бота, того прибираємо зі списку й повідомляємо адміна."""
    data = load_subs()
    if data is None:
        return
    changed = False
    for chat in blocked:
        info = data["subs"].pop(str(chat), None)
        if info:
            changed = True
            if admin.isdigit() and str(chat) != admin:
                quietly("sendMessage", chat_id=admin, text=f"ℹ️ {info['n']} ({gtext(info)}) заблокував(ла) бота, тому видалено зі списку.")
    if changed:
        save_subs(data)


if __name__ == "__main__":
    main()
