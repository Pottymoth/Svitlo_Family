"""Пише в Telegram-групу, коли змінюється графік відключень Львівобленерго."""
import hashlib
import html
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
        when = "сьогодні" if day == today else day.strftime("%d.%m")
        title = "🔄 Графік змінився" if key in old else "💡 Графік"
        lines = [f"{title} на {when} ({day:%d.%m.%Y})", ""]
        for group, status in chosen.items():
            name = wanted.get(group)
            label = f"{name} (гр. {group})" if name else f"Група {group}"
            mark = "✅" if "немає" not in status else "❌"
            changed = " ⚠️" if key in old and old[key].get(group) != status else ""
            lines.append(f"{mark} {label}: {status}{changed}")
        if updated != datetime.min:
            lines += ["", f"Станом на {updated:%H:%M %d.%m}"]
        lines.append(SITE)
        messages.append("\n".join(lines))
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


def send(chat_id, text):
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    url = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendMessage"
    for attempt in range(1, 5):
        try:
            urllib.request.urlopen(url, data=body, timeout=30).close()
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
    today = datetime.now(ZoneInfo("Europe/Kyiv")).date()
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
            for message in messages:
                send(chat_id, message)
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
