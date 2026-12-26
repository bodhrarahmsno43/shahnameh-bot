"""
بات تلگرام شاهنامه - نسخه ۲
متغیرهای Railway:
  BOT_TOKEN          (الزامی)
  ANTHROPIC_API_KEY  (اختیاری؛ برای «سوال و پاسخ» و «نثر ساده»)
  CLAUDE_MODEL       (اختیاری؛ پیش‌فرض claude-haiku-5-5)
"""
import asyncio
import html
import io
import json
import os
import time

import httpx
from telegram import (BotCommand, InlineKeyboardButton, InlineKeyboardMarkup,
                      ReplyKeyboardMarkup, ReplyKeyboardRemove, Update)
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

API = "https://api.ganjoor.net/api"
ROOT_URL = "/ferdousi/shahname"
PAGE = 8
MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")

LINE = "✦ ━━━━━━━ ❖ ━━━━━━━ ✦"
MODES = {
    "a": "🎧 آوای حماسه",
    "p": "📜 گنجینه ابیات",
    "s": "📖 روایت پارسی",
    "q": "🧠 میدان دانایی",
    "h": "🧭 راهنما",
}
DESCS = {
    "a": "شاهنامه صوتی",
    "p": "شعر شاهنامه",
    "s": "خلاصه‌ی شاهنامه به صورت نثر ساده",
    "q": "هر سوالی راجب شاهنامه دارید بپرسید",
    "h": "آموزش کار با بات",
}
STYLES = os.environ.get("BUTTON_STYLES", "1") == "1"
BOTTOM_MENU = os.environ.get("BOTTOM_MENU", "0") == "1"   # منوی همیشگی پایین صفحه (پیش‌فرض خاموش)


def btn(text, data, style=None):
    """دکمه‌ی شیشه‌ای؛ style: primary (آبی) | success (سبز) | danger (قرمز)"""
    if style and STYLES:
        return InlineKeyboardButton(text, callback_data=data, api_kwargs={"style": style})
    return InlineKeyboardButton(text, callback_data=data)


PART_INFO = {
    "i": ("📜", "مقدمه و دیباچه", "primary"),
    "m": ("🌙", "بخش اساطیری", "danger"),
    "h": ("🛡️", "بخش پهلوانی", "primary"),
    "t": ("🏛️", "بخش تاریخی", "primary"),
}
HOME_LABEL = "🏠 منوی اصلی"
KING_ICONS = ["👑", "⚔️", "🛡️", "🐉", "🏹", "🔥", "🦅", "🌙", "🏰", "🦁"]

BIO = (
    "<b>به نام ایران، به نام فرهنگ و خرد؛</b>\n\n"
    "به میراث پارس خوش آمدی؛\n"
    "جایی که شکوهِ روزگاران کهن، در واژه‌ها زنده است و روایتِ نیاکان، "
    "هنوز در گوشِ تاریخ طنین‌انداز.\n\n"
    "اینجا، گذشته را می‌خوانیم تا ریشه‌های فردا را فراموش نکنیم.\n\n"
    "<b>𓆩 میراث پارس؛ روایتِ جاودانگی 𓆪</b>"
)

def norm(t):
    t = str(t)
    for a, b in (("ي", "ی"), ("ك", "ک"), ("ة", "ه"), ("ؤ", "و"), ("أ", "ا"), ("إ", "ا"), ("پ", "ب")):
        t = t.replace(a, b)
    for ch in ("\u200c", " ", "ـ", "ً", "ٌ", "ٍ", "َ", "ُ", "ِ", "ّ", "ْ", "‌"):
        t = t.replace(ch, "")
    return t


# فرهنگ‌نامه‌ی داخلی (بدون نیاز به هوش مصنوعی): ((کلیدواژه‌ها), پاسخ)
GLOSSARY = [
    (("رخش",), "رخش اسب افسانه‌ای رستم است؛ اسبی نیرومند و باهوش به رنگ سرخ‌وسفید که رستم او را از میان گله‌ای برگزید و در همه‌ی نبردها همراهش بود."),
    (("شبدیز",), "شبدیز اسب سیاه‌رنگ و نامدار خسروپرویز، پادشاه ساسانی است."),
    (("سیمرغ",), "سیمرغ پرنده‌ای اسطوره‌ای و دانا است که بر فراز البرز آشیان دارد. او زال را پرورد و بعدها در درمان زخم‌های رستم و راز کشتن اسفندیار راه نشان داد."),
    (("زال", "دستان"), "زال پسر سام و پدر رستم است. موی او از زمان تولد سپید بود، پس سام او را رها کرد و سیمرغ او را بزرگ کرد. بعدها عاشق رودابه شد."),
    (("رستم", "تهمتن"), "رستم بزرگ‌ترین پهلوان شاهنامه است؛ فرزند زال و رودابه و سوار بر رخش. او با دیوان، اژدها و دشمنان ایران جنگید و در «هفت‌خان» آزمون‌های سختی را گذراند."),
    (("سهراب",), "سهراب پسر رستم و تهمینه است. او ناآگاهانه با پدرش جنگید و به دست او کشته شد؛ از غم‌انگیزترین داستان‌های شاهنامه."),
    (("تهمینه",), "تهمینه دختر پادشاه سمنگان، همسر رستم و مادر سهراب است."),
    (("گردآفرید",), "گردآفرید دختر گژدهم و دلاور دژ سپید است که در نبرد با سهراب شجاعت بسیار نشان داد."),
    (("رودابه",), "رودابه دختر مهراب کابلی، همسر زال و مادر رستم است."),
    (("سودابه",), "سودابه همسر کاووس است که به سیاوش دل بست، اما چون سیاوش نپذیرفت به او تهمت زد. سیاوش برای اثبات پاکی خود از آتش گذشت."),
    (("سیاوش",), "سیاوش پسر پاک‌دل کاووس است. او برای اثبات بی‌گناهی از آتش گذشت، سپس به توران رفت و با فرنگیس ازدواج کرد، اما سرانجام به فرمان افراسیاب کشته شد."),
    (("کیخسرو",), "کیخسرو پسر سیاوش و فرنگیس است. او با کمک گیو به ایران آمد، به پادشاهی رسید، انتقام پدر را از افراسیاب گرفت و در پایان ناپدید شد."),
    (("افراسیاب",), "افراسیاب شاه توران و بزرگ‌ترین دشمن ایرانیان است که سیاوش را کشت و سرانجام به دست کیخسرو از میان رفت."),
    (("گرسیوز",), "گرسیوز برادر افراسیاب است که با بدگویی از سیاوش، او را به کشته شدن رساند."),
    (("پیران",), "پیران ویسه پهلوان و وزیر خردمند افراسیاب است که با وجود تورانی بودن، با ایرانیان مهربان بود و از سیاوش و کیخسرو نگهداری کرد."),
    (("هومان",), "هومان پهلوان نامدار تورانی و برادر پیران است."),
    (("ضحاک",), "ضحاک پادشاهی ستمگر است که از بوسه‌ی اهریمن دو مار بر شانه‌اش روییدند. او هزار سال بر ایران حکومت کرد و با قیام کاوه آهنگر و پادشاهی فریدون پایان یافت."),
    (("کاوه",), "کاوه آهنگر مردی از مردم بود که علیه ستم ضحاک شورید. پیش‌بند چرمین او پرچم قیام و بعدها «درفش کاویانی» شد."),
    (("درفشکاویان", "درفشکاویانی"), "درفش کاویانی پرچم ملی ایرانیان است که از پیش‌بند چرمین کاوه آهنگر ساخته شد و با گوهر آراسته گشت."),
    (("فریدون",), "فریدون پادشاه دادگر ایران است که ضحاک را شکست داد و جهان را میان سه پسرش، سلم و تور و ایرج، بخش کرد."),
    (("ایرج",), "ایرج کوچک‌ترین و مهربان‌ترین پسر فریدون است که ایران به او رسید. برادرانش سلم و تور از روی حسد او را کشتند."),
    (("سلم", "تور"), "سلم و تور دو پسر بزرگ فریدون‌اند که از حسد، برادر کوچک‌تر خود ایرج را کشتند و منوچهر انتقام او را گرفت."),
    (("منوچهر",), "منوچهر نوه‌ی ایرج است که انتقام او را از سلم و تور گرفت و در دوران او زال و رستم پدید آمدند."),
    (("کیومرث",), "کیومرث نخستین پادشاه شاهنامه است که بر کوه نشست و جامه‌ی پلنگ پوشید و مردم را به فرهنگ و آیین آورد."),
    (("هوشنگ",), "هوشنگ نوه‌ی کیومرث است که آتش را کشف کرد و جشن سده را بنیان نهاد."),
    (("تهمورث",), "تهمورث ملقب به دیوبند است؛ دیوان را به بند کشید و به او نوشتن آموختند."),
    (("جمشید",), "جمشید پادشاهی نامدار است که فنون زندگی و پیشه‌ها را به مردم آموخت و نوروز را بنا نهاد، اما با غرور خود فره‌ی ایزدی را از دست داد."),
    (("فرهایزدی", "فره"), "فره‌ی ایزدی نیرویی آسمانی است که شایستگی پادشاهی را به شاه می‌دهد. وقتی شاه مغرور یا ستمگر شود، فره از او جدا می‌شود؛ چنان‌که از جمشید گسست."),
    (("کاووس", "کاوس"), "کیکاووس پادشاه هوسباز ایران است که به مازندران لشکر کشید، اسیر و نابینا شد و رستم با گذشتن از هفت‌خان او را رهانید."),
    (("هفتخان",), "هفت‌خان رستم هفت آزمون سخت است: نبرد با شیر، گذر از بیابان بی‌آب، کشتن اژدها، رویارویی با زن جادو، گرفتن اولاد، شکست ارژنگ دیو و در پایان کشتن دیو سپید."),
    (("دیوسپید",), "دیو سپید نیرومندترین دیو مازندران است که رستم در هفتمین خان او را کشت؛ خون جگرش بینایی کاووس را بازگرداند."),
    (("اکوان",), "اکوان دیو دیوی است که رستم او را از زمین بلند کرد و بر خاک کوبید."),
    (("گیو",), "گیو پسر گودرز و پهلوان ایرانی است که کیخسرو را از توران به ایران آورد."),
    (("گودرز",), "گودرز کشوادگان پهلوان کهنسال و دانای ایران و پدر گیو است."),
    (("بیژن",), "بیژن پسر گیو است که عاشق منیژه شد، افراسیاب او را در چاهی زندانی کرد و رستم او را رهاند."),
    (("منیژه",), "منیژه دختر افراسیاب است که دلباخته‌ی بیژن شد و در چاه با او همراه ماند."),
    (("توس",), "توس سپهسالار ایران و پسر نوذر است."),
    (("فرود",), "فرود پسر سیاوش و جریره است که به دست ایرانیان به ناحق کشته شد و کشته شدنش از غم‌های بزرگ شاهنامه است."),
    (("سام",), "سام نریمان نیای رستم و پدر زال است."),
    (("اسفندیار",), "اسفندیار شاهزاده‌ی روئین‌تن و پسر گشتاسب است که در نبرد با رستم، با تیر دوشاخه‌ی گز به چشم کشته شد."),
    (("گشتاسب",), "گشتاسب پدر اسفندیار است که دین زرتشت را پذیرفت اما برای نگه‌داشتن تاج، پسرش را به نبرد با رستم فرستاد."),
    (("بهمن",), "بهمن پسر اسفندیار است که برای خون پدر به خاندان رستم تاخت."),
    (("اسکندر",), "اسکندر در شاهنامه پسر داراب و دختر فیلقوس است که بر ایران پادشاه شد و با داراب‌زاده دارا جنگید."),
    (("اردشیربابکان", "اردشیر"), "اردشیر بابکان بنیانگذار سلسله‌ی ساسانی است که اردوان را شکست داد و ایران را دوباره یکپارچه کرد."),
    (("بهرامگور",), "بهرام گور پادشاه ساسانی است که شکارچی ماهری بود و به شکار گور (گورخر) نام‌آور شد."),
    (("انوشیروان", "نوشینروان"), "انوشیروان پادشاه دادگر ساسانی است که وزیر دانایش بزرگمهر بود و به عدالت شهرت دارد."),
    (("بزرگمهر", "بوذرجمهر"), "بزرگمهر وزیر خردمند و فرزانه‌ی انوشیروان است که پاسخ‌های هوشمندانه‌اش در شاهنامه آمده است."),
    (("خسروپرویز", "پرویز"), "خسروپرویز پادشاه ساسانی و صاحب اسب شبدیز است که عاشق شیرین بود."),
    (("شیرین",), "شیرین همسر خسروپرویز است. نکته: داستان فرهاد و کوه‌کنی از نظامی گنجوی است و در شاهنامه نیامده."),
    (("یزدگرد",), "یزدگرد سوم آخرین پادشاه ساسانی است که با حمله‌ی عرب‌ها شکست خورد و شاهنامه با پایان کار او به سر می‌رسد."),
    (("فردوسی",), "حکیم ابوالقاسم فردوسی توسی (حدود ۳۲۹ تا ۴۱۱–۴۱۶ هجری قمری) سراینده‌ی شاهنامه است."),
    (("شاهنامه",), "شاهنامه حماسه‌ی ملی ایران است که فردوسی در نزدیک به سی سال و حدود پنجاه هزار بیت سرود. آن را از کیومرث تا فروپاشی ساسانیان روایت می‌کند."),
]
GLOSS_N = [(tuple(norm(k) for k in keys), text) for keys, text in GLOSSARY]


def find_answer(question):
    qn = norm(question)
    best, best_len = None, 0
    for keys, text in GLOSS_N:
        for k in keys:
            if k in qn and len(k) > best_len:
                best, best_len = text, len(k)
    return best


# بازگویی ساده‌ی پادشاهی‌ها: ((کلیدواژه‌های عنوان), نام, متن)
KINGS_PROSE = [
    (("کیومرث",), "کیومرث", "کیومرث نخستین پادشاه جهان بود. او بر کوه نشست، جامه‌ی پلنگ پوشید و مردم را گرد خود آورد و خوردن و پوشیدن و زندگی را به آنان آموخت. دیوی سیاه پسرش سیامک را کشت. نوه‌ی او، هوشنگ، با لشکری از جانوران و پریان به جنگ دیو رفت و انتقام گرفت."),
    (("هوشنگ",), "هوشنگ", "هوشنگ روزی در کوه با سنگی به سنگ دیگر زد و جرقه‌ای پدید آمد؛ این‌گونه آتش کشف شد. او آتش را مقدس شمرد و جشن سده را بنیان گذاشت. همچنین آهن‌کاری، کشاورزی و رام کردن چهارپایان را به مردم آموخت."),
    (("تهمورث",), "تهمورث", "تهمورث که به او دیوبند می‌گفتند، پشم و ریسندگی را به مردم یاد داد. او دیوان را به بند کشید و آنان برای رهایی، نوشتن را به او آموختند."),
    (("جمشید",), "جمشید", "جمشید هفتصد سال پادشاه بود. در روزگار او ابزار جنگی، پارچه‌بافی، ساختمان‌سازی و دسته‌بندی مردم پدید آمد و روز نوروز بنا شد. اما او مغرور شد و خود را همتای خدا دانست. فره‌ی ایزدی از او جدا شد و ضحاک بر او پیروز گشت."),
    (("ضحاک",), "ضحاک", "ضحاک جوانی عرب‌نژاد بود که اهریمن فریبش داد و بر دو شانه‌اش دو مار رویاند. غذای مارها مغز دو جوان بود و هر روز دو نفر قربانی می‌شدند. هزار سال ستم بر ایران گذشت تا کاوه‌ی آهنگر که فرزندانش کشته شده بودند، علیه او قیام کرد و فریدون را به پادشاهی رساند."),
    (("فریدون",), "فریدون", "فریدون با یاری کاوه بر ضحاک پیروز شد و او را در کوه دماوند به بند کشید. سپس جهان را میان سه پسرش بخش کرد: ایران به ایرج، روم به سلم و توران به تور رسید. دو برادر بزرگ‌تر از حسد ایرج را کشتند و نوه‌ی او منوچهر انتقام گرفت."),
    (("منوچهر",), "منوچهر", "منوچهر نوه‌ی ایرج بود و انتقام او را از سلم و تور گرفت. در روزگار او پهلوان بزرگ سام و پسرش زال دیده می‌شوند. زال با رودابه‌ی کابلی عاشق شد و از پیوندشان رستم زاده شد."),
    (("نوذر",), "نوذر", "نوذر پسر منوچهر بود و شاهی ناتوان داشت. افراسیاب، شاه توران، به ایران تاخت و او را کشت. زال و پهلوانان ایرانی پس از آن زو را به پادشاهی رساندند."),
    (("کیقباد", "کیقباد"), "کیقباد", "ایران در آشوب بود که رستم به فرمان زال به البرز رفت و کیقباد را به پادشاهی آورد. او نخستین شاه کیانی است و با کمک پهلوانان دشمنان توران را عقب راند."),
    (("کاووس", "کاوس"), "کیکاووس", "کیکاووس شاهی هوسباز بود. به مازندران لشکر کشید، اسیر دیوان شد و بینایی‌اش را از دست داد. رستم از هفت‌خان گذشت و او را رهانید. در روزگار او داستان‌های سودابه و سیاوش و نبرد غم‌انگیز رستم و سهراب رخ می‌دهد."),
    (("کیخسرو",), "کیخسرو", "کیخسرو پسر سیاوش بود که در توران به دنیا آمد. گیو او را به ایران آورد و او پادشاه شد. کیخسرو انتقام خون پدر را از افراسیاب گرفت. در پایان فرمانروایی، با دلی از دنیا بریده، به کوه رفت و ناپدید شد."),
    (("لهراسب",), "لهراسب", "لهراسب پس از کیخسرو به پادشاهی رسید. او پس از سال‌ها فرمانروایی تاج را به پسرش گشتاسب سپرد و خود به گوشه‌گیری رفت."),
    (("گشتاسب",), "گشتاسب", "در روزگار گشتاسب زرتشت دین خود را آورد و شاه آن را پذیرفت. اسفندیار روئین‌تن شاه را در جنگ با دشمنان یاری کرد، اما گشتاسب برای نگه‌داشتن تاج، او را به نبرد با رستم فرستاد. اسفندیار در این نبرد با تیر دوشاخه‌ی گز کشته شد."),
    (("بهمن",), "بهمن", "بهمن پسر اسفندیار بود. او برای انتقام خون پدر به خاندان رستم لشکر کشید و در پایان پادشاهی را به دست گرفت."),
    (("داراب", "دارا"), "داراب و دارا", "داراب و پس از او پسرش دارا پادشاه شدند. دارا با اسکندر که از نسل فیلقوس بود جنگید و از او شکست خورد، و اسکندر بر ایران چیره شد."),
    (("اسکندر",), "اسکندر", "اسکندر پس از دارا بر ایران پادشاه شد. او به سفرهای دور رفت، سرزمین‌های بسیار دید و در شاهنامه با فرزانگی و دلاوری توصیف شده است."),
    (("اشکانیان", "اشکانی"), "اشکانیان", "پس از اسکندر، دوران اشکانیان آمد. فردوسی این دوره را بسیار کوتاه آورده و پس از آن اردشیر بابکان سلسله‌ی ساسانی را بنیان گذاشت."),
    (("اردشیربابکان", "اردشیرپاپکان"), "اردشیر بابکان", "اردشیر بابکان در جوانی بر اردوان، آخرین شاه اشکانی، پیروز شد و پادشاهی ساسانی را بنیان نهاد. او ایران را دوباره یکپارچه کرد و دین و دادگری را برپا داشت."),
    (("بهرامگور",), "بهرام گور", "بهرام گور شاهی شکارچی و بزمی بود. او در شکار گور (گورخر) مهارت داشت و داستان‌های بسیاری از شکار و بزم او گفته شده است."),
    (("انوشیروان", "نوشینروان"), "انوشیروان", "انوشیروان به دادگری مشهور بود. وزیر فرزانه‌ی او بزرگمهر بود و پاسخ‌های هوشمندانه‌اش بسیار آمده است."),
    (("خسروپرویز", "پرویز"), "خسروپرویز", "خسروپرویز با اسب شبدیز و همسرش شیرین شناخته می‌شود. او در دوره‌ای پرشکوه و سپس پرآشوب پادشاه بود."),
    (("یزدگردبزهگر", "بزهگر"), "یزدگرد بزه‌گر", "یزدگرد بزه‌گر پدر بهرام گور بود. او شاهی سخت‌گیر شد و بر مردم ستم کرد. پسرش بهرام در حیره نزد منذر پرورش یافت. یزدگرد سرانجام به شکلی ناگهانی از دنیا رفت و بهرام به پادشاهی رسید."),
    (("یزدگرد",), "یزدگرد", "یزدگرد سوم آخرین پادشاه ساسانی بود. با حمله‌ی عرب‌ها و نبرد قادسیه، ایران شکست خورد و شاهنامه با پایان کار او به پایان می‌رسد."),
]
KINGS_PROSE += [
    (("زو",), "زو", "زو پسر تهماسب، پس از نوذر پادشاه شد. روزگار او با خشکسالی و قحطی همراه بود و او با دادگری و آبادانی مردم را یاری کرد. در این دوره زال و پهلوانان ایران افراسیاب را از ایران راندند."),
    (("گرشاسب", "گرشاسپ"), "گرشاسب", "گرشاسب پسر زو بود. او پس از پدر شاه شد و کوتاه‌زمانی فرمان راند. پس از او، رستم به فرمان زال کیقباد را از البرز آورد."),
    (("ذوالاکتاف", "ذوالاکتاف"), "شاپور ذوالاکتاف", "شاپور ذوالاکتاف از کودکی شاه بود. چون عرب‌ها به ایران تاختند، او با لشکر به آنان حمله کرد و سران‌شان را سخت گوشمالی داد، برای همین «ذوالاکتاف» (شانه‌شکن) نام گرفت. سپس در روم گرفتار شد و با نیرنگ از بند گریخت."),
    (("قباد",), "قباد", "قباد پدر انوشیروان است. در روزگار او مزدک پدید آمد و شاه آیین او را پذیرفت؛ سرانجام انوشیروان مزدک و پیروانش را از میان برد."),
    (("پیروز",), "پیروز", "پیروز پادشاه ساسانی با خشنواز، شاه هیاطله، جنگید و در دام او افتاد و شکست خورد."),
    (("بلاش",), "بلاش", "پس از پیروز، برادرش بلاش پادشاه شد و کوتاه‌زمانی فرمان راند."),
    (("هرمزد",), "هرمزد", "هرمزد پسر انوشیروان بود. او با بزرگان ایران بدرفتاری کرد؛ بهرام چوبین، سپهبد او، به او شورید و آشوب در کشور درگرفت. سرانجام هرمزد را از میان برداشتند و خسروپرویز پادشاه شد."),
    (("بهرامچوبین", "چوبین"), "بهرام چوبین", "بهرام چوبین سپهبد هرمزد بود که بر ترکان پیروز شد، اما از شاه دلگیر شد و شورید. خسروپرویز از ایران گریخت و با یاری قیصر روم دوباره به تخت بازگشت."),
    (("شیرویه",), "شیرویه", "شیرویه پسر خسروپرویز است. او پدر را به زندان افکند و کشت و خود پادشاه شد، اما کوتاه‌زمانی فرمان راند."),
    (("پوراندخت", "آزرمیدخت"), "پوراندخت و آزرمیدخت", "پوراندخت و آزرمیدخت دختران خسروپرویزند که در روزگار آشفته‌ی پایان ساسانیان بر تخت نشستند."),
    (("اردشیر",), "اردشیر", "اردشیر از شاهان ساسانی است که پس از اردشیر بابکان در شاهنامه یاد می‌شود."),
    (("شاپور",), "شاپور", "شاپور پسر اردشیر بابکان است و پس از پدر پادشاه شد؛ او راه پدر را در دادگری و آبادانی ادامه داد."),
]
KINGS_N = [(tuple(norm(k) for k in keys), name, text) for keys, name, text in KINGS_PROSE]


def find_prose(title):
    tn = norm(title)
    if "بادشاهی" in tn:                  # (پ در norm به ب تبدیل می‌شود)
        tn = tn.split("بادشاهی", 1)[1]
    best = None                         # (موقعیت، -طول کلید، نام، متن)
    for keys, name, text in KINGS_N:
        for k in keys:
            if len(k) <= 2:
                ok = tn == k
                pos = 0
            else:
                pos = tn.find(k)
                ok = pos >= 0
            if ok:
                cand = (pos, -len(k), name, text)
                if best is None or cand[:2] < best[:2]:
                    best = cand
    return (best[2], best[3]) if best else None


# ---------- ابزارها ----------
async def get(path, **params):
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{API}{path}", params=params)
        r.raise_for_status()
        return r.json()


async def root_cat_id():
    data = await get("/ganjoor/cat", url=ROOT_URL)
    return data["cat"]["id"]


async def ask_claude(system, user, max_tokens=900):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    async with httpx.AsyncClient(timeout=90) as c:
        r = await c.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": MODEL, "max_tokens": max_tokens, "system": system,
                  "messages": [{"role": "user", "content": user}]},
        )
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"]).strip()


def esc(t):
    return html.escape(str(t))


async def edit_or_send(q, text, **kw):
    try:
        await q.edit_message_text(text, **kw)
    except BadRequest as e:
        if "not modified" in str(e).lower():
            return
        await q.message.chat.send_message(text, **kw)


async def send_long(chat, text, **kw):
    for i in range(0, len(text), 3800):
        await chat.send_message(text[i:i + 3800], **kw)


async def send_blocks(chat, header, blocks, limit=3800):
    """بیت‌ها را بدون بریدن وسط بیت، در چند پیام می‌فرستد."""
    chunk = header
    for b in blocks:
        if len(chunk) + len(b) + 2 > limit:
            await chat.send_message(chunk)
            chunk = ""
        chunk += ("\n\n" if chunk else "") + b
    if chunk:
        await chat.send_message(chunk)


# ---------- نگارگری‌های قدیمی شاهنامه (ویکی‌مدیا کامنز) ----------
COMMONS = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "ShahnamehTelegramBot/1.0 (educational Telegram bot)"}
PAINT_CACHE = {}

# ((کلیدواژه‌های فارسی عنوان), نام انگلیسی برای جست‌وجو)
PAINT_EN = [
    (("کیومرث",), "Kayumars"), (("هوشنگ",), "Hushang"), (("تهمورث",), "Tahmuras"),
    (("جمشید",), "Jamshid"), (("ضحاک",), "Zahhak"), (("فریدون",), "Faridun"),
    (("ایرج",), "Iraj"), (("منوچهر",), "Manuchihr"), (("نوذر",), "Nowzar"),
    (("زال",), "Zal"), (("رودابه",), "Rudaba"), (("رستم",), "Rustam"),
    (("سهراب",), "Sohrab"), (("کیقباد",), "Kay Qubad"), (("کاووس", "کاوس"), "Kay Kavus"),
    (("سیاوش",), "Siyavush"), (("کیخسرو",), "Kay Khusrau"), (("افراسیاب",), "Afrasiab"),
    (("بیژن", "منیژه"), "Bizhan Manizha"), (("لهراسب",), "Luhrasp"),
    (("گشتاسب",), "Gushtasp"), (("اسفندیار",), "Isfandiyar"), (("بهمن",), "Bahman"),
    (("داراب", "دارا"), "Darab"), (("اسکندر",), "Iskandar"),
    (("اردشیربابکان", "اردشیر"), "Ardashir"), (("شاپور",), "Shapur"),
    (("بهرامگور",), "Bahram Gur"), (("بهرامچوبین", "چوبین"), "Bahram Chubin"),
    (("انوشیروان", "نوشینروان"), "Anushirvan"), (("خسروپرویز", "پرویز"), "Khusrau Parviz"),
    (("شیرین",), "Shirin"), (("شیرویه",), "Shiruya"), (("یزدگرد",), "Yazdgird"),
    (("قباد",), "Qubad"), (("هرمزد",), "Hurmuzd"), (("سیمرغ",), "Simurgh"),
    (("کاوه",), "Kawa"), (("هفتخان",), "Haft Khan Rustam"),
]
PAINT_EN_N = [(tuple(norm(k) for k in keys), en) for keys, en in PAINT_EN]


def paint_queries(title):
    tn = norm(title)
    if "بادشاهی" in tn:
        tn = tn.split("بادشاهی", 1)[1]
    best = None
    for keys, en in PAINT_EN_N:
        for k in keys:
            pos = tn.find(k)
            if pos >= 0:
                cand = (pos, -len(k), en)
                if best is None or cand[:2] < best[:2]:
                    best = cand
    qs = []
    if best:
        qs += [f"Shahnameh {best[2]}", f"Shahnama {best[2]}", f"Shah Tahmasp {best[2]}"]
    qs.append("Shahnameh miniature")
    return qs


def parse_commons(data):
    """از پاسخ API فقط تصویرهای بدون حق نشر (مالکیت عمومی) و مرتبط با شاهنامه را برمی‌گرداند."""
    pages = (data.get("query") or {}).get("pages") or {}
    out = []
    for pg in sorted(pages.values(), key=lambda x: x.get("index", 999)):
        info = (pg.get("imageinfo") or [{}])[0]
        mime = info.get("mime", "")
        if mime not in ("image/jpeg", "image/png"):
            continue
        lic = ((info.get("extmetadata") or {}).get("LicenseShortName") or {}).get("value", "").lower()
        if not ("public domain" in lic or lic.startswith("pd") or "cc0" in lic):
            continue
        title = pg.get("title", "")
        if not any(w in title.lower() for w in ("shah", "firdaus", "ferdow", "firdow")):
            continue
        url = info.get("thumburl") or info.get("url")
        if url:
            out.append((url, title.replace("File:", "").rsplit(".", 1)[0]))
    return out


async def fetch_painting(title):
    key = tuple(paint_queries(title))
    if key in PAINT_CACHE:
        return PAINT_CACHE[key]
    result = None
    async with httpx.AsyncClient(timeout=40, headers=UA, follow_redirects=True) as c:
        for qtext in key:
            r = await c.get(COMMONS, params={
                "action": "query", "format": "json", "generator": "search",
                "gsrnamespace": 6, "gsrlimit": 12, "gsrsearch": qtext,
                "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": 1000})
            r.raise_for_status()
            found = parse_commons(r.json())
            if found:
                url, name = found[0]
                img = await c.get(url)
                img.raise_for_status()
                if len(img.content) < 9_000_000:
                    result = (img.content, name)
                    break
    PAINT_CACHE[key] = result
    return result


async def send_painting(chat, title):
    """نگارگری قدیمی مرتبط را (در صورت پیدا شدن) می‌فرستد؛ در صورت هر مشکلی بی‌صدا رد می‌شود."""
    try:
        res = await fetch_painting(title)
        if res:
            data, name = res
            await chat.send_photo(io.BytesIO(data))
    except Exception:
        pass


# ---------- ویکی‌پدیای فارسی (برای پرسش و خلاصه) ----------
WIKI = "https://fa.wikipedia.org/w/api.php"


async def wiki_extract(query, chars=800):
    """مقدمه‌ی مرتبط‌ترین مقاله‌ی ویکی‌پدیای فارسی درباره‌ی شاهنامه را برمی‌گرداند."""
    async with httpx.AsyncClient(timeout=25, headers=UA) as c:
        r = await c.get(WIKI, params={
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": query, "gsrlimit": 4, "gsrnamespace": 0,
            "prop": "extracts", "exintro": 1, "explaintext": 1, "exchars": chars})
        r.raise_for_status()
        pages = (r.json().get("query") or {}).get("pages") or {}
    for pg in sorted(pages.values(), key=lambda x: x.get("index", 999)):
        ex = (pg.get("extract") or "").strip()
        if ex and any(w in ex for w in ("شاهنامه", "فردوسی")):
            cut = max(ex.rfind("."), ex.rfind("؛"), ex.rfind("؟"))
            if cut > 200:
                ex = ex[:cut + 1]
            return pg.get("title", ""), ex
    return None


# ---------- خواننده‌ی درجا (همه‌چیز در یک پیام ویرایش می‌شود) ----------
POEM_CACHE = {}


async def load_poem(poem_id):
    if poem_id not in POEM_CACHE:
        if len(POEM_CACHE) > 150:
            POEM_CACHE.clear()
        POEM_CACHE[poem_id] = await get(f"/ganjoor/poem/{poem_id}", recitations="true")
    return POEM_CACHE[poem_id]


def verse_pages(poem, limit=3000):
    verses = [v["text"] for v in poem.get("verses", [])]
    blocks = ["\n".join(verses[i:i + 2]) for i in range(0, len(verses), 2)]
    pages, cur = [], ""
    for b in blocks:
        if cur and len(cur) + len(b) + 2 > limit:
            pages.append(cur)
            cur = ""
        cur += ("\n\n" if cur else "") + b
    if cur:
        pages.append(cur)
    return pages or ["(متنی برای این بخش پیدا نشد)"]


async def prose_text(poem):
    pid = poem.get("id")
    title = poem.get("title", "")
    os.makedirs("prose", exist_ok=True)
    path = os.path.join("prose", f"{pid}.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read()
    verses = [v["text"] for v in poem.get("verses", [])]
    if os.environ.get("ANTHROPIC_API_KEY") and verses:
        try:
            body = await ask_claude(
                "تو راوی شاهنامه‌ی فردوسی هستی. ابیات داده‌شده را بخوان، داستان آن را "
                "خلاصه کن و به نثر ساده و روان فارسی امروزی بنویس. فقط از همین ابیات "
                "استفاده کن؛ رویداد یا نام جدیدی اضافه نکن. حداکثر ۲۵۰ کلمه. فقط خود "
                "متن را بنویس.", "\n".join(verses[:300]), max_tokens=900)
            if body:
                try:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(body)
                except OSError:
                    pass
                return body
        except Exception:
            pass
    found = find_prose(poem.get("fullTitle") or title)
    if found:
        return f"خلاصه‌ی «{found[0]}»:\n{found[1]}"
    try:
        wk = await wiki_extract(f"{title} شاهنامه")
        if wk:
            return wk[1] + "\n\n(ویکی‌پدیا)"
    except Exception:
        pass
    return None


async def render_reader(mode, poem_id, page):
    poem = await load_poem(poem_id)
    title = poem.get("title", "")
    pages = [""]
    if mode == "p":
        pages = verse_pages(poem)
        page = max(0, min(page, len(pages) - 1))
        text = f"📜 {title}\n{LINE}\n\n{pages[page]}"
        if len(pages) > 1:
            text += f"\n\n📄 صفحه {fa_digits(page + 1)} از {fa_digits(len(pages))}"
    elif mode == "s":
        body = await prose_text(poem) or "خلاصه‌ی ساده‌ی این بخش هنوز آماده نیست."
        text = f"📖 {title}\n{LINE}\n\n{body[:3500]}"
    else:
        text = f"🎧 {title}\n{LINE}"
    rows = []
    if mode == "p" and len(pages) > 1:
        nav = []
        if page > 0:
            nav.append(btn("◀️ صفحه قبل", f"r|p|{poem_id}|{page-1}", "primary"))
        if page < len(pages) - 1:
            nav.append(btn("صفحه بعد ▶️", f"r|p|{poem_id}|{page+1}", "primary"))
        rows.append(nav)
    labels = {"p": "📜 ابیات", "s": "📖 روایت نثری", "a": "🎧 آوای حماسه"}
    rows.append([btn(labels[m], f"r|{m}|{poem_id}|0", "primary")
                 for m in ("p", "s", "a") if m != mode])
    nxt = (poem.get("next") or {}).get("id")
    prv = (poem.get("previous") or {}).get("id")
    sec = []
    if prv:
        sec.append(btn("⏮ قسمت قبل", f"r|{mode}|{prv}|0"))
    if nxt:
        sec.append(btn("⏭ قسمت بعد", f"r|{mode}|{nxt}|0", "primary"))
    if sec:
        rows.append(sec)
    cat = poem.get("category") or poem.get("cat") or {}
    cid = cat.get("id")
    rows.append([btn("🔙 فهرست قسمت‌ها", f"cp|{mode}|{cid}|0" if cid else f"m|{mode}")])
    rows.append([btn(HOME_LABEL, "home", "success")])
    return text, InlineKeyboardMarkup(rows), poem


async def send_recitations(chat, poem):
    recs = poem.get("recitations") or []
    sent = 0
    for r in recs[:3]:
        url = r.get("mp3Url")
        if url:
            await chat.send_audio(url, title=poem.get("title", ""),
                                  performer=r.get("audioArtist", "گنجور"))
            sent += 1
    if not sent:
        await chat.send_message("🎧 برای این بخش فایل صوتی منتشرشده‌ای پیدا نشد.")


# ---------- منوها ----------
def main_menu():
    def b(k):
        return btn(MODES[k], f"m|{k}", "primary")
    return InlineKeyboardMarkup([[b("a"), b("p")], [b("s"), b("q")], [b("h")]])


def reply_menu():
    """منوی همیشگی پایین صفحه"""
    return ReplyKeyboardMarkup(
        [[MODES["a"], MODES["p"]], [MODES["s"], MODES["q"]], [MODES["h"]]],
        resize_keyboard=True, is_persistent=True)


async def send_home(chat, ctx, with_bottom_menu=False):
    ctx.user_data["qa"] = False
    # منوی همیشگی پایین صفحه: روی یک خط تزئینی (پاک نمی‌شود، وگرنه کیبورد هم می‌رود)
    if with_bottom_menu:
        await chat.send_message(
            LINE, reply_markup=reply_menu() if BOTTOM_MENU else ReplyKeyboardRemove())
    await chat.send_message(BIO, parse_mode=ParseMode.HTML, reply_markup=main_menu())


# ---------- آمار کاربران ----------
DATA_DIR = os.environ.get("DATA_DIR", "data")
USERS_FILE = os.path.join(DATA_DIR, "users.json")
ADMIN_ID = os.environ.get("ADMIN_ID", "").strip()


def load_users():
    try:
        with open(USERS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_users(users):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(users, f)
    except OSError:
        pass


async def track_user(update, ctx):
    """فقط شناسه‌ی عددی و زمان اولین ورود ذخیره می‌شود (بدون اسم و اطلاعات دیگر)."""
    uid = str(update.effective_user.id)
    users = load_users()
    if uid not in users:
        users[uid] = int(time.time())
        save_users(users)
        if ADMIN_ID:
            try:
                await ctx.bot.send_message(
                    ADMIN_ID, f"👤 یک کاربر جدید وارد بات شد\nتعداد کل: {fa_digits(len(users))}")
            except Exception:
                pass


async def stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ADMIN_ID or str(update.effective_user.id) != ADMIN_ID:
        return
    users = load_users()
    now = time.time()
    day = sum(1 for t in users.values() if now - t < 86400)
    week = sum(1 for t in users.values() if now - t < 7 * 86400)
    await update.message.reply_text(
        f"📊 آمار بات\n\nکل کاربران: {fa_digits(len(users))}\n"
        f"۲۴ ساعت گذشته: {fa_digits(day)}\nهفت روز گذشته: {fa_digits(week)}")


async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await track_user(update, ctx)
    await send_home(update.message.chat, ctx, with_bottom_menu=True)


def paged_keyboard(items, page, cb_item, back, icons=False):
    s = page * PAGE
    rows = []
    for n, (label, i) in enumerate(items[s:s + PAGE]):
        icon = KING_ICONS[(s + n) % len(KING_ICONS)] if icons else "🔹"
        rows.append([btn(f"{icon} {label}", cb_item(i), "primary")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ قبلی", callback_data=f"{back}|{page-1}"))
    if s + PAGE < len(items):
        nav.append(InlineKeyboardButton("بعدی ▶️", callback_data=f"{back}|{page+1}"))
    if nav:
        rows.append(nav)
    rows.append([btn("🏠 بازگشت به آغاز", "home", "success")])
    return InlineKeyboardMarkup(rows)


STRUCT = {}
_lock = asyncio.Lock()


def fa_digits(n):
    return str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def _find_idx(titles, keys):
    for i, t in enumerate(titles):
        tn = norm(t)
        if any(norm(k) in tn for k in keys):
            return i
    return None


async def build_structure():
    """فهرست پادشاهان را می‌گیرد و به چهار بخش (مقدمه/اساطیری/پهلوانی/تاریخی) تقسیم می‌کند."""
    if STRUCT.get("ready"):
        return STRUCT
    async with _lock:
        if STRUCT.get("ready"):
            return STRUCT
        cid = await root_cat_id()
        data = await get(f"/ganjoor/cat/{cid}", poems="false")
        kids = sorted(data["cat"]["children"], key=lambda c: c.get("id"))
        titles = [k["title"] for k in kids]
        n = len(kids)
        i_m = _find_idx(titles, ("کیومرث",))
        i_h = _find_idx(titles, ("منوچهر",))
        i_t = _find_idx(titles, ("داراب", "اسکندر"))
        if None in (i_m, i_h, i_t) or not (i_m < i_h < i_t):
            i_m, i_h, i_t = 0, max(1, n // 8), max(2, int(n * 0.6))
        groups = {"i": kids[:i_m], "m": kids[i_m:i_h], "h": kids[i_h:i_t], "t": kids[i_t:]}
        STRUCT["parts"] = {k: [(c["title"], c["id"]) for c in v] for k, v in groups.items()}
        STRUCT["part_of"] = {c["id"]: k for k, v in groups.items() for c in v}
        STRUCT["counts"] = {}
        STRUCT["ready"] = True
        asyncio.create_task(_fill_counts(groups))
    return STRUCT


async def _fill_counts(groups):
    sem = asyncio.Semaphore(5)

    async def one(c):
        async with sem:
            try:
                d = await get(f"/ganjoor/cat/{c['id']}", poems="true")
                return len(d["cat"].get("poems") or [])
            except Exception:
                return 0
    for key, kids in groups.items():
        counts = await asyncio.gather(*(one(c) for c in kids))
        STRUCT["counts"][key] = sum(counts)


async def parts_menu(mode):
    st = await build_structure()
    rows = []
    for key in ("i", "m", "h", "t"):
        if not st["parts"].get(key):
            continue
        icon, name, style = PART_INFO[key]
        label = f"{icon} {name}"
        cnt = st["counts"].get(key)
        if cnt:
            label += f" · {fa_digits(cnt)} قسمت"
        if key == "m":
            label += " ⭐ پیشنهادی"
        rows.append([btn(label, f"pt|{mode}|{key}|0", style)])
    rows.append([btn(HOME_LABEL, "home", "success")])
    text = (f"{LINE}\n<b>{esc(MODES[mode])}</b>\n<i>{esc(DESCS[mode])}</i>\n\n"
            f"بخش مورد نظر را برگزینید:\n{LINE}")
    return text, InlineKeyboardMarkup(rows)


async def show_cats(q, mode, page=0):
    text, kb = await parts_menu(mode)
    await edit_or_send(q, text, parse_mode=ParseMode.HTML, reply_markup=kb)


async def show_part_kings(q, mode, part, page):
    st = await build_structure()
    icon, name, _ = PART_INFO[part]
    kb = paged_keyboard(st["parts"][part], page, lambda i: f"c|{mode}|{i}|0",
                        f"pt|{mode}|{part}", icons=True)
    rows = list(kb.inline_keyboard)
    rows.insert(-1, [btn("🔙 بخش‌ها", f"m|{mode}")])
    await edit_or_send(q, 
        f"{LINE}\n{icon} <b>{esc(name)}</b>\n<i>{esc(MODES[mode])} ◂ {esc(DESCS[mode])}</i>\n\n"
        f"پادشاهی مورد نظر را برگزینید:\n{LINE}",
        parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(rows))


async def back_to_part(mode, cat_id):
    st = await build_structure()
    part = st["part_of"].get(cat_id)
    return btn("🔙 فهرست پادشاهان", f"pt|{mode}|{part}|0" if part else f"m|{mode}")


async def show_poems(q, mode, cat_id, page, with_image=False):
    data = await get(f"/ganjoor/cat/{cat_id}", poems="true")
    if with_image and page == 0:
        asyncio.create_task(send_painting(q.message.chat, data["cat"]["title"]))
    if mode == "s" and with_image:
        found = find_prose(data["cat"]["title"])
        if found:
            name, text = found
            kb = InlineKeyboardMarkup([
                [btn("📚 قسمت‌ها", f"cp|{mode}|{cat_id}|0", "primary")],
                [await back_to_part(mode, cat_id)],
                [btn("🏠 بازگشت به آغاز", "home", "success")]])
            await edit_or_send(q, 
                f"{LINE}\n📖 <b>{esc(name)}</b>\n{LINE}\n\n{esc(text)}",
                parse_mode=ParseMode.HTML, reply_markup=kb)
            return
    poems = data["cat"]["poems"]
    items = [(p["title"], p["id"]) for p in poems]
    kb = paged_keyboard(items, page, lambda i: f"r|{mode}|{i}|0", f"cp|{mode}|{cat_id}")
    rows = list(kb.inline_keyboard)
    rows.insert(-1, [await back_to_part(mode, cat_id)])
    await edit_or_send(q, 
        f"{LINE}\n👑 <b>{esc(data['cat']['title'])}</b>\n{LINE}",
        parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(rows))


# ---------- محتوا ----------
async def show_poem(q, mode, poem_id):
    chat = q.message.chat
    poem = await get(f"/ganjoor/poem/{poem_id}", recitations="true")
    title = poem["title"]
    verses = [v["text"] for v in poem["verses"]]

    if mode == "p":
        blocks = ["\n".join(verses[i:i + 2]) for i in range(0, len(verses), 2)]
        await send_blocks(chat, f"📜 {title}\n{LINE}", blocks)

    elif mode == "a":
        recs = poem.get("recitations") or []
        if not recs:
            await chat.send_message("🎧 برای این بخش فایل صوتی منتشرشده‌ای پیدا نشد.")
        for r in recs[:3]:
            url = r.get("mp3Url")
            if url:
                await chat.send_audio(url, title=title,
                                      performer=r.get("audioArtist", "گنجور"))

    elif mode == "s":
        await show_prose(chat, poem_id, title, verses)


async def show_prose(chat, poem_id, title, verses):
    os.makedirs("prose", exist_ok=True)
    path = os.path.join("prose", f"{poem_id}.txt")
    if os.path.exists(path):  # متن دست‌نویس یا ذخیره‌شده
        with open(path, encoding="utf-8") as f:
            body = f.read()
    else:
        await chat.send_message("⏳ در حال نوشتن بازگویی ساده‌ی این بخش…")
        text = "\n".join(verses[:300])
        body = await ask_claude(
            "تو راوی شاهنامه‌ی فردوسی هستی. ابیات داده‌شده را بخوان، داستان آن را "
            "خلاصه کن و به نثر ساده و روان فارسی امروزی بنویس. فقط از همین ابیات "
            "استفاده کن؛ رویداد یا نام جدیدی اضافه نکن. حداکثر ۲۵۰ کلمه. فقط خود "
            "متن را بنویس.",
            text, max_tokens=900)
        if not body:
            await chat.send_message(
                "خلاصه‌ی ساده‌ی این بخش هنوز آماده نیست. برای خواندن متن اصلی، "
                "«گنجینه ابیات» را ببینید.")
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
        except OSError:
            pass
    await send_long(chat, f"📖 {title}\n{LINE}\n\n{body}\n\n"
                          "(بازگویی ساده؛ برای متن اصلی «گنجینه ابیات» را ببینید)")


# ---------- پرسش و پاسخ ----------
async def search_verses(question):
    """جست‌وجوی متن در شاهنامه‌ی گنجور؛ اگر نتیجه‌ای بود چند بیت مرتبط برمی‌گرداند."""
    cid = await root_cat_id()
    data = await get("/ganjoor/poems/search", term=question[:100], catId=cid,
                     PageNumber=1, PageSize=3)
    items = data if isinstance(data, list) else data.get("items", [])
    out = []
    for it in items[:3]:
        text = it.get("excerpt") or it.get("text") or ""
        title = it.get("fullTitle") or it.get("title") or ""
        if text:
            out.append(f"{text.strip()}\n— {title}")
    if not out:
        return None
    return "ابیات مرتبط در شاهنامه:\n\n" + "\n\n".join(out)


QA_SYSTEM = (
    "تو دستیار آگاه شاهنامه‌ی فردوسی هستی. فقط درباره‌ی شاهنامه، فردوسی، "
    "شخصیت‌ها، داستان‌ها و فرهنگ ایران باستان مرتبط با آن پاسخ بده. اگر سوال "
    "نامرتبط بود مودبانه بگو فقط درباره‌ی شاهنامه می‌توانی کمک کنی. پاسخ ساده، "
    "دقیق و حداکثر ۱۵۰ کلمه باشد. اگر مطمئن نیستی صادقانه بگو."
)


HELP = (
    f"{LINE}\n🧭 <b>راهنمای بات شاهنامه</b>\n{LINE}\n\n"
    "<b>چطور کار کنم؟</b>\n"
    "یکی از دکمه‌های منو را بزنید؛ همه‌چیز در همین یک پیام عوض می‌شود. "
    "مسیر همیشه این است: <b>دسته ← بخش ← پادشاه ← قسمت</b>. "
    "دستورهای /start و /menu هم منو را دوباره باز می‌کنند.\n\n"
    "🎧 <b>آوای حماسه</b>\nشاهنامه‌ی صوتی. قسمت را که باز کنید، "
    "فایل خوانش‌ها برایتان فرستاده می‌شود.\n\n"
    "📜 <b>گنجینه ابیات</b>\nمتن شعر شاهنامه؛ هر بیت در دو سطر زیر هم. "
    "شعرهای بلند صفحه‌صفحه است (◀️ صفحه قبل / صفحه بعد ▶️).\n\n"
    "📖 <b>روایت پارسی</b>\nخلاصه‌ی شاهنامه به نثر ساده. روی پادشاهان خلاصه‌ی "
    "آماده دارد و زیر هر قسمت هم دکمه‌ی «روایت نثری» هست.\n\n"
    "🧠 <b>میدان دانایی</b>\nپرسش و پاسخ: هر سوالی درباره‌ی شاهنامه، "
    "شخصیت‌ها و داستان‌ها را بنویسید و بفرستید.\n\n"
    "<b>بخش‌های شاهنامه</b>\n"
    "📜 مقدمه و دیباچه: آغاز کتاب و ستایش‌ها\n"
    "🌙 اساطیری ⭐: از کیومرث تا پیش از منوچهر (برای شروع بهترین جاست)\n"
    "🛡️ پهلوانی: از منوچهر تا پیش از داراب؛ دوران رستم و سهراب و سیاوش\n"
    "🏛️ تاریخی: از داراب و اسکندر تا یزدگرد، آخرین شاه ساسانی\n\n"
    "<b>دکمه‌های داخل هر قسمت</b>\n"
    "◀️ ▶️ صفحه قبل و بعد  |  ⏮ ⏭ قسمت قبل و بعد\n"
    "🔙 بازگشت به فهرست  |  🏠 منوی اصلی\n\n"
    "🖼 با باز کردن هر پادشاه، در صورت وجود یک نگارگری قدیمی شاهنامه هم نمایش داده می‌شود."
)


def help_view():
    kb = InlineKeyboardMarkup([[btn(HOME_LABEL, "home", "success")]])
    return HELP, kb


def q_intro():
    kb = InlineKeyboardMarkup([[btn("🏠 بازگشت به آغاز", "home", "success")]])
    text = (f"{LINE}\n<b>{esc(MODES['q'])}</b>\n{LINE}\n\n"
            "هر سوالی راجب شاهنامه دارید بپرسید.")
    return text, kb


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    txt = (update.message.text or "").strip()
    chat = update.message.chat
    if txt == HOME_LABEL:
        await send_home(chat, ctx)
        return
    for k, label in MODES.items():
        if txt == label:
            if k == "h":
                ctx.user_data["qa"] = False
                text, kb = help_view()
                await chat.send_message(text, parse_mode=ParseMode.HTML, reply_markup=kb)
            elif k == "q":
                ctx.user_data["qa"] = True
                text, kb = q_intro()
                await chat.send_message(text, parse_mode=ParseMode.HTML, reply_markup=kb)
            else:
                ctx.user_data["qa"] = False
                text, kb = await parts_menu(k)
                await chat.send_message(text, parse_mode=ParseMode.HTML, reply_markup=kb)
            return
    if not ctx.user_data.get("qa"):
        await update.message.reply_text("برای شروع /start را بزنید 🌿")
        return
    now = time.time()
    if now - ctx.user_data.get("last_q", 0) < 4:
        await update.message.reply_text("لطفاً چند ثانیه صبر کنید ⏳")
        return
    ctx.user_data["last_q"] = now
    question = update.message.text.strip()[:500]

    answer = find_answer(question)          # ۱) فرهنگ‌نامه‌ی داخلی
    if not answer:
        try:                                # ۲) هوش مصنوعی (اگر کلید باشد)
            answer = await ask_claude(QA_SYSTEM, question, max_tokens=500)
        except Exception:
            answer = None
    if not answer:
        try:                                # ۳) ویکی‌پدیای فارسی
            wk = await wiki_extract(f"{question} شاهنامه")
            if wk:
                answer = wk[1] + "\n\n(ویکی‌پدیا)"
        except Exception:
            answer = None
    if not answer:
        try:                                # ۴) ابیات مرتبط از گنجور
            answer = await search_verses(question)
        except Exception:
            answer = None
    if not answer:
        answer = ("پاسخ این سوال را پیدا نکردم 🙏 اسم شخصیت یا رویداد را "
                  "(مثلاً رستم، سیمرغ، ضحاک، سیاوش، هفت‌خان) در پرسش بیاورید.")
    kb = InlineKeyboardMarkup([[btn("🏠 بازگشت به آغاز", "home", "success")]])
    await update.message.reply_text(f"❓ {esc(question)}\n{LINE}\n{esc(answer)}",
                                    parse_mode=ParseMode.HTML, reply_markup=kb)


# ---------- کلیک دکمه‌ها ----------
async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    p = q.data.split("|")
    try:
        if p[0] == "home":
            ctx.user_data["qa"] = False
            await edit_or_send(q, BIO, parse_mode=ParseMode.HTML, reply_markup=main_menu())
        elif p[0] == "m":
            if p[1] == "h":
                ctx.user_data["qa"] = False
                text, kb = help_view()
                await edit_or_send(q, text, parse_mode=ParseMode.HTML, reply_markup=kb)
            elif p[1] == "q":
                ctx.user_data["qa"] = True
                text, kb = q_intro()
                await edit_or_send(q, text, parse_mode=ParseMode.HTML, reply_markup=kb)
            else:
                ctx.user_data["qa"] = False
                await show_cats(q, p[1], 0)
        elif p[0] == "pt":
            await show_part_kings(q, p[1], p[2], int(p[3]))
        elif p[0] in ("c", "cp"):
            await show_poems(q, p[1], int(p[2]), int(p[3]), with_image=(p[0] == "c"))
        elif p[0] == "r":
            mode, pid, page = p[1], int(p[2]), int(p[3])
            if mode == "s" and not os.path.exists(os.path.join("prose", f"{pid}.txt")):
                await edit_or_send(q, "⏳ در حال آماده‌سازی…")
            text, kb, poem = await render_reader(mode, pid, page)
            await edit_or_send(q, text, reply_markup=kb)
            if mode == "a":
                await send_recitations(q.message.chat, poem)
    except Exception as e:
        await q.message.chat.send_message(f"خطا در دریافت اطلاعات: {e}")


async def post_init(app):
    await app.bot.set_my_commands([
        BotCommand("start", "آغاز و نمایش منوی اصلی 🌟"),
        BotCommand("menu", "منوی اصلی 🏠"),
    ])
    try:
        await build_structure()
    except Exception:
        pass


def main():
    app = (Application.builder().token(os.environ["BOT_TOKEN"])
           .post_init(post_init).build())
    app.add_handler(CommandHandler(["start", "menu"], start))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.run_polling()


if __name__ == "__main__":
    main()
