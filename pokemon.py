import os, struct, requests, tempfile
from bs4 import BeautifulSoup
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    CallbackQueryHandler,
    ContextTypes,
)

SEX_OFF = 0x0008
MONEY_KEY_OFF = 0x00AC
MONEY_OFF = 0x1490


def checksums(data):
    for block in (0, 1):
        base = block * 0x1000
        seg_end = base + 0x0FF6
        seg = data[base:seg_end]
        total = 0
        count = (len(seg) - 2) // 4
        for i in range(count):
            word = seg[i * 4 : (i + 1) * 4]
            total += int.from_bytes(word, "little")
        total &= 0xFFFFFFFF
        low = total & 0xFFFF
        high = (total >> 16) & 0xFFFF
        checksum = (low + high) & 0xFFFF
        data[seg_end : seg_end + 2] = struct.pack("<H", checksum)


def gender_change_text(data, choice):
    current = data[SEX_OFF]
    if choice == "male":
        selected = 0
    else:
        selected = 1
    if selected == current:
        return "Пол уже соответствует запросу"
    data[SEX_OFF] = selected
    return "Пол изменён"


def money_change_text(data, money):
    key_bytes = data[MONEY_KEY_OFF : MONEY_KEY_OFF + 4]
    key = struct.unpack("<I", key_bytes)[0]
    encrypted = (money ^ key) & 0xFFFFFFFF
    data[MONEY_OFF : MONEY_OFF + 4] = struct.pack("<I", encrypted)
    return "Деньги изменены"


def fetch_pokemon_location_text(name):
    sw = requests.get(f"https://www.serebii.net/pokedex-swsh/{name}/")
    soup_sw = BeautifulSoup(sw.content, "html.parser")
    title = soup_sw.find("title").get_text()
    idx = title.find("#")
    if idx == -1:
        return "Такого покемона нет"
    num_str = "".join(ch for ch in title[idx + 1 :] if ch.isdigit())
    num = int(num_str)
    rs = requests.get(f"https://www.serebii.net/pokedex-rs/{num:03d}.shtml")
    soup_rs = BeautifulSoup(rs.content, "html.parser")
    anchor = soup_rs.find("a", attrs={"name": "location"})
    if not anchor:
        return "В этом поколении такого покемона нет"
    cell = anchor.find_next("table").find("td", class_="fooinfo")
    return cell.get_text(strip=True)


def get_item_methods_text(item):
    page = item.strip().replace(" ", "_").title()
    url = f"https://bulbapedia.bulbagarden.net/wiki/{page}"
    response = requests.get(url)
    if response.status_code != 200:
        return "Такого предмета нет"
    soup = BeautifulSoup(response.text, "html.parser")
    acq = soup.find("span", id="Acquisition")
    if not acq:
        acq = soup.find("span", id="Acquisition_methods")
    if not acq:
        acq = soup.find("span", id="Obtaining")
    table = acq.find_next("table")
    finite = []
    repeatable = []
    rows = table.find_all("tr")[1:]
    for row in rows:
        cells = row.find_all(["th", "td"])
        if not cells:
            continue
        games = cells[0].get_text()
        if "R S" in games or "Emerald" in games or "E" in games:
            links = cells[1].find_all("a")
            finite_names = [a.get_text(strip=True) for a in links]
            if not finite_names:
                parts = cells[1].get_text(separator=";")
                finite_names = [x.strip() for x in parts.split(";") if x.strip()]
            if len(cells) > 2:
                links2 = cells[2].find_all("a")
                repeatable_names = [a.get_text(strip=True) for a in links2]
                if not repeatable_names:
                    parts2 = cells[2].get_text(separator=";")
                    repeatable_names = [
                        x.strip() for x in parts2.split(";") if x.strip()
                    ]
            else:
                repeatable_names = []
            finite = finite_names
            repeatable = repeatable_names
            break
    parts = []
    if finite:
        parts.append("Finite: " + ", ".join(finite))
    if repeatable:
        parts.append("Repeatable: " + ", ".join(repeatable))
    if parts:
        return "\n".join(parts)
    else:
        return "В этом поколении нет"


def main_keyboard():
    buttons = [
        [InlineKeyboardButton("Изменить пол", callback_data="op_gender")],
        [InlineKeyboardButton("Изменить деньги", callback_data="op_money")],
        [InlineKeyboardButton("Где поймать покемона", callback_data="op_poke")],
        [InlineKeyboardButton("Как получить предмет", callback_data="op_item")],
    ]
    return InlineKeyboardMarkup(buttons)


async def start(update, context):
    await update.message.reply_text(
        "Привет, выбери интересующую функцию:", reply_markup=main_keyboard()
    )


async def menu_choice(update, context):
    q = update.callback_query
    await q.answer()
    context.user_data["op"] = q.data
    if q.data in ("op_gender", "op_money"):
        await q.message.reply_text("Пришли .sav файл")
    elif q.data == "op_poke":
        await q.message.reply_text("Введи имя покемона:")
    else:
        await q.message.reply_text("Введи название предмета:")


async def handle_file(update, context):
    doc = update.message.document
    op = context.user_data.get("op")
    if not doc or not doc.file_name.endswith(".sav"):
        await update.message.reply_text("Нужен .sav файл")
        return
    path = os.path.join(tempfile.gettempdir(), doc.file_name)
    file = await context.bot.get_file(doc.file_id)
    await file.download_to_drive(path)
    context.user_data["sav_path"] = path

    if op == "op_money":
        await update.message.reply_text("Введи новое количество монет:")
        return

    data = bytearray(open(path, "rb").read())
    current = data[SEX_OFF]
    if current == 0:
        gender_text = "мужской"
    else:
        gender_text = "женский"
    await update.message.reply_text(f"Текущий пол: {gender_text}")
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Male", callback_data="gender_male")],
            [InlineKeyboardButton("Female", callback_data="gender_female")],
        ]
    )
    await update.message.reply_text("Выбери пол:", reply_markup=kb)


async def handle_text(update, context):
    op = context.user_data.get("op")
    text = update.message.text.strip()
    if op == "op_poke":
        result = fetch_pokemon_location_text(text.lower())
        await update.message.reply_text(result)
        context.user_data.pop("op", None)
        await update.message.reply_text(
            "Привет, выбери интересующую функцию:", reply_markup=main_keyboard()
        )
        return
    if op == "op_item":
        result = get_item_methods_text(text)
        await update.message.reply_text(result)
        context.user_data.pop("op", None)
        await update.message.reply_text(
            "Привет, выбери интересующую функцию:", reply_markup=main_keyboard()
        )
        return
    if op == "op_money":
        path = context.user_data.get("sav_path")
        data = bytearray(open(path, "rb").read())
        valid = False
        try:
            money = int(text)
            if 0 <= money <= 999999:
                valid = True
        except ValueError:
            valid = False
        if not valid:
            await update.message.reply_text(
                "Неверное значение: введите число от 0 до 999999"
            )
            return
        msg = money_change_text(data, money)
        checksums(data)
        with open(path, "wb") as f:
            f.write(data)
        with open(path, "rb") as f:
            await update.message.reply_document(
                InputFile(f, filename=os.path.basename(path)), caption=msg
            )
        context.user_data.pop("op", None)
        await update.message.reply_text(
            "Привет, выбери интересующую функцию:", reply_markup=main_keyboard()
        )


async def handle_gender_button(update, context):
    data = bytearray(open(context.user_data.get("sav_path"), "rb").read())
    if update.callback_query.data == "gender_male":
        choice = "male"
    else:
        choice = "female"
    msg = gender_change_text(data, choice)
    checksums(data)
    with open(context.user_data.get("sav_path"), "wb") as f:
        f.write(data)
    await update.callback_query.answer()
    with open(context.user_data.get("sav_path"), "rb") as f:
        await update.callback_query.message.reply_document(
            InputFile(f, filename=os.path.basename(f.name)), caption=msg
        )
    context.user_data.pop("op", None)
    await update.callback_query.message.reply_text(
        "Привет, выбери интересующую функцию:", reply_markup=main_keyboard()
    )


if __name__ == "__main__":
    app = (
        ApplicationBuilder()
        .token(os.environ["BOT_TOKEN"])
        .build()
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(menu_choice, pattern="^op_"))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_file))
    app.add_handler(CallbackQueryHandler(handle_gender_button, pattern="^gender_"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.run_polling()
