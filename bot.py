"""Пише в Telegram-групу, коли змінюється графік відключень Львівобленерго."""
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
from datetime import datetime
from zoneinfo import ZoneInfo

API = "https://api.loe.lviv.ua/api/menus?page=1&type=photo-grafic"
SITE = "https://poweron.loe.lviv.ua/"
STATE = "state.json"


def fetch():
    req = urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/ld+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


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
    stamp = re.search(r"станом на\s+(\d{2}:\d{2})\s+(\d{2}\.\d{2}\.\d{4})", text)
    updated = datetime.strptime(" ".join(stamp.groups()), "%H:%M %d.%m.%Y") if stamp else datetime.min
    return datetime.strptime(day[1], "%d.%m.%Y").date(), updated, groups


def schedules(data, today):
    """Найсвіжіший графік для сьогодні й наступних днів."""
    parsed = [p for p in map(parse, texts(data)) if p]
    if not parsed:
        raise SystemExit("Не знайшов жодного графіка: мабуть, сайт змінив формат.")
    result = {}
    for day, updated, groups in sorted(parsed, key=lambda p: (p[0], p[1])):
        if day >= today:
            result[day] = (updated, groups)
    return result


def wanted_groups(setting):
    """'1.1=Мама, 3.2=Ми' -> {'1.1': 'Мама', '3.2': 'Ми'}; порожньо = усі групи."""
    result = {}
    for part in filter(None, (p.strip() for p in setting.split(","))):
        group, _, name = part.partition("=")
        result[group.strip()] = name.strip()
    return result


def intervals(status):
    return re.findall(r"з\s+(\d{1,2}:\d{2})\s+до\s+(\d{1,2}:\d{2})", status)


def minutes(clock):
    hours, mins = map(int, clock.split(":"))
    return hours * 60 + mins


def duration(total):
    hours, mins = divmod(total, 60)
    return " ".join(p for p in (f"{hours} год" if hours else "", f"{mins} хв" if mins else "") if p)


def draw(title, rows, stamp=""):
    """PNG-картка з графіком; None, якщо малювати нема чим (тоді піде лише текст)."""
    try:
        from PIL import Image, ImageDraw, ImageFont

        def font(size, bold=True):
            name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/" + name, size * 2)

        big, head, times_font, mid, small = font(60), font(36), font(54), font(30, False), font(24, False)
    except (ImportError, OSError):
        return None
    if not rows:
        return None

    back, card, white, grey = "#0f172a", "#1e293b", "#f8fafc", "#94a3b8"
    light, dark, red = "#22c55e", "#475569", "#fb7185"
    heights = [270 + 108 * max(len(times), 1) for _, times in rows]
    width, height = 1080, 230 + sum(h + 30 for h in heights) + 70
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

    top = 230
    for (label, times), h in zip(rows, heights):
        box(50, top, 1030, top + h, 36, card)
        text(95, top + 62, label, head, white)
        off = sum(minutes(end) - minutes(start) for start, end in times)
        text(985, top + 62, f"без світла {duration(off)}" if off else "світло весь день",
             mid, red if off else light, "rm")

        y = top + 120
        for start, end in times:
            box(95, y, 985, y + 90, 24, "#334155")
            box(95, y, 111, y + 90, 8, red)
            text(145, y + 45, f"{start} – {end}", times_font, white)
            text(950, y + 45, duration(minutes(end) - minutes(start)), mid, grey, "rm")
            y += 108
        if not times:
            box(95, y, 985, y + 90, 24, "#334155")
            text(540, y + 45, "Вимкнень не планують", head, light, "mm")
            y += 108

        # шкала доби: жовте світло, сіре вимкнення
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
            text(95 + hour * 890 / 24, y + 76, f"{hour:02d}:00", small, grey, anchor)
        top += h + 30

    for x, colour, name in ((330, light, "є світло"), (600, dark, "нема світла")):
        box(x, height - 62, x + 30, height - 32, 8, colour)
        text(x + 45, height - 47, name, small, grey)
    out = io.BytesIO()
    image.resize((width, height), Image.LANCZOS).save(out, "PNG")
    return out.getvalue()


def build(found, old, wanted, today):
    messages, state = [], {}
    for day, (updated, groups) in sorted(found.items()):
        chosen = {g: groups[g] for g in (wanted or sorted(groups)) if g in groups}
        if not chosen:
            continue
        key = day.isoformat()
        state[key] = chosen
        if old.get(key) == chosen:
            continue
        date = f"{day:%d.%m}"
        when = "Сьогодні" if day == today else "Завтра" if (day - today).days == 1 else ""
        heading = f"на {when.lower()}, {date}" if when else f"на {date}"
        head = f"🔄 Графік {heading} змінився" if key in old else f"💡 Графік {heading}"
        lines, unknown, rows = [head], [], []
        stamp = ""
        if updated != datetime.min:
            stamp = f"{updated:%H:%M}" if updated.date() == today else f"{updated:%H:%M %d.%m}"
        for group, status in chosen.items():
            if key in old and old[key].get(group) == status and len(chosen) > 1:
                continue
            label = wanted.get(group) or f"Група {group}"
            times = intervals(status)
            lines.append("")
            if times:
                lines.append(f"❌ {label}: світла не буде")
                lines += [f"      від {start} до {end}" for start, end in times]
            elif "немає" not in status:
                lines.append(f"✅ {label}: вимкнень не планують")
            else:
                lines.append(f"❗ {label}: {status}")
                unknown.append(lines[-1])  # на картинці цього немає, тож лишаємо в підписі
                continue
            rows.append((label, times))
        link = ["", "❓ Чому немає світла:", SITE]
        caption = "\n".join([head, *unknown, *link])
        full = "\n".join(lines + link)  # коли картинку намалювати не вдалося
        title = f"{when}, {date}" if when else date
        messages.append((caption, full, (title, rows, stamp)))
    return messages, state


def recipients(env):
    """{chat_id: {група: ім'я}}. Спільний чат: CHAT_ID + GROUPS; особисті: CHATS='3.2=111, 4.1=222'."""
    result = {}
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
        return urllib.request.Request(base + "sendMessage", urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode())
    edge = "svitlo-boundary-7f3a9c"
    body = b"".join(
        f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in (("chat_id", chat_id), ("caption", text))
    )
    body += (f'--{edge}\r\nContent-Disposition: form-data; name="photo"; filename="svitlo.png"\r\n'
             "Content-Type: image/png\r\n\r\n").encode() + picture + f"\r\n--{edge}--\r\n".encode()
    return urllib.request.Request(base + "sendPhoto", body, {"Content-Type": f"multipart/form-data; boundary={edge}"})


def send(chat_id, text, picture=None):
    request = request_for(chat_id, text, picture)
    for attempt in range(1, 5):
        try:
            urllib.request.urlopen(request, timeout=30).close()
            return
        except urllib.error.HTTPError:
            raise  # Telegram відмовив: повтор не допоможе
        except OSError:
            if attempt == 4:
                raise
            time.sleep(5 * attempt)


def key_for(chat_id):
    """Відбиток отримувача: репозиторій публічний, тому ID у state.json не пишемо."""
    return hashlib.sha256(f"{os.getenv('BOT_TOKEN', '')}:{chat_id}".encode()).hexdigest()[:16]


def main():
    now = datetime.now(ZoneInfo("Europe/Kyiv"))
    if now.hour < 7:
        # Тиха година: нічого не шлемо й не запам'ятовуємо, о 07:00 прийде свіжий графік.
        print("Тиха година (00:00-07:00), нічого не надсилаю.")
        return
    today = now.date()
    try:
        with open(STATE, encoding="utf-8") as f:
            old = json.load(f)
    except FileNotFoundError:
        old = {}
    found = schedules(fetch(), today)
    people = recipients(os.environ)
    if not people:
        raise SystemExit("Немає отримувачів: перевірте секрет CHATS.")
    state = {}
    for number, (chat_id, wanted) in enumerate(people.items(), 1):
        key = key_for(chat_id)
        previous = old.get(key, {})
        messages, new = build(found, only(previous, wanted), wanted, today)
        try:
            for caption, full, card in messages:
                picture = draw(*card)
                send(chat_id, caption if picture else full, picture)
        except OSError as error:
            # Не запам'ятовуємо: цьому отримувачу спробуємо ще раз наступного разу.
            print(f"Отримувач {number} з {len(people)}: не вдалося надіслати: {error}")
            new = previous
        else:
            print(f"Отримувач {number} з {len(people)}: надіслано {len(messages)}")
        state[key] = new
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
