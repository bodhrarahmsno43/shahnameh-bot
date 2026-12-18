
import os
import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes)

API = "https://api.ganjoor.net/api"
ROOT_URL = "/ferdousi/shahname"
PAGE = 10
MODES = {"a": "🎧 شاهنامه صوتی", "p": "📜 شاهنامه به شعر", "s": "📖 شاهنامه به نثر ساده"}


async def get(path, **params):
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{API}{path}", params=params)
        r.raise_for_status()
        return r.json()


async def root_cat_id():
    data = await get("/ganjoor/cat", url=ROOT_URL)
    return data["cat"]["id"]


def main_menu():
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(t, callback_data=f"m|{k}")] for k, t in MODES.items()]
    )


async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("به بات شاهنامه خوش آمدید 🌹\nیک دسته را انتخاب کنید:",
                                    reply_markup=main_menu())


def paged_keyboard(items, mode, page, cb_item, back):
    start_i = page * PAGE
    rows = [[InlineKeyboardButton(label, callback_data=cb_item(i))]
            for label, i in items[start_i:start_i + PAGE]]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ قبلی", callback_data=f"{back}|{page-1}"))
    if start_i + PAGE < len(items):
        nav.append(InlineKeyboardButton("بعدی ▶️", callback_data=f"{back}|{page+1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton("🏠 منوی اصلی", callback_data="home")])
    return InlineKeyboardMarkup(rows)


async def show_cats(q, mode, page):
    cid = await root_cat_id()
    data = await get(f"/ganjoor/cat/{cid}", poems="false")
    kids = sorted(data["cat"]["children"], key=lambda c: c.get("id"))
    items = [(c["title"], c["id"]) for c in kids]
    kb = paged_keyboard(items, mode, page,
                        cb_item=lambda i: f"c|{mode}|{i}|0",
                        back=f"mp|{mode}")
    await q.edit_message_text(f"{MODES[mode]}\nقسمت مورد نظر را انتخاب کنید:", reply_markup=kb)


async def show_poems(q, mode, cat_id, page):
    data = await get(f"/ganjoor/cat/{cat_id}", poems="true")
    poems = data["cat"]["poems"]
    items = [(p["title"], p["id"]) for p in poems]
    kb = paged_keyboard(items, mode, page,
                        cb_item=lambda i: f"o|{mode}|{i}",
                        back=f"cp|{mode}|{cat_id}")
    rows = list(kb.inline_keyboard)
    rows.insert(-1, [InlineKeyboardButton("🔙 بازگشت به فهرست", callback_data=f"m|{mode}")])
    await q.edit_message_text(data["cat"]["title"], reply_markup=InlineKeyboardMarkup(rows))


async def send_long(chat, text):
    for i in range(0, len(text), 4000):
        await chat.send_message(text[i:i + 4000])


async def show_poem(q, mode, poem_id):
    chat = q.message.chat
    poem = await get(f"/ganjoor/poem/{poem_id}", recitations="true")
    title = poem["title"]

    if mode == "p":
        verses = [v["text"] for v in poem["verses"]]
        lines = [f"{verses[i]}  ***  {verses[i+1]}" if i + 1 < len(verses) else verses[i]
                 for i in range(0, len(verses), 2)]
        await send_long(chat, f"📜 {title}\n\n" + "\n".join(lines))

    elif mode == "a":
        recs = poem.get("recitations") or []
        if not recs:
            await chat.send_message("برای این بخش فایل صوتی منتشرشده‌ای پیدا نشد.")
        for r in recs[:3]:
            url = r.get("mp3Url")
            if url:
                await chat.send_audio(url, title=title,
                                      performer=r.get("audioArtist", "گنجور"))

    else:
        path = os.path.join("prose", f"{poem_id}.txt")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                await send_long(chat, f"📖 {title}\n\n" + f.read())
        else:
            await chat.send_message("نثر ساده‌ی این بخش هنوز اضافه نشده است.")


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    p = q.data.split("|")
    try:
        if p[0] == "home":
            await q.edit_message_text("یک دسته را انتخاب کنید:", reply_markup=main_menu())
        elif p[0] == "m":
            await show_cats(q, p[1], 0)
        elif p[0] == "mp":
            await show_cats(q, p[1], int(p[2]))
        elif p[0] in ("c", "cp"):
            await show_poems(q, p[1], int(p[2]), int(p[3]))
        elif p[0] == "o":
            await show_poem(q, p[1], int(p[2]))
    except Exception as e:
        await q.message.chat.send_message(f"خطا در دریافت اطلاعات: {e}")


def main():
    app = Application.builder().token(os.environ["BOT_TOKEN"]).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(on_button))
    app.run_polling()


if __name__ == "__main__":
    main()
