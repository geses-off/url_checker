import asyncio
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.utils.markdown import hbold, hcode
from app.checker import analyze_availability
import dotenv
import os
import httpx
import random

dotenv.load_dotenv()

TOKEN=os.getenv("BOT_TOKEN")
RKN_LIST_PATH=os.getenv("RKN_PATH","app/rkn.csv")
API_KEY = ""
WORKER_URL = os.getenv("WORKER_URL")
#proxy_url = os.getenv("PROXY_URL", "http://10.10.10.1:8080" )

#session = AiohttpSession(proxy=proxy_url)
#bot = Bot(token=TOKEN, session=session)
bot = Bot(token=TOKEN)
dp = Dispatcher()

active_checks = {}

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    text = (
        f"👋 {hbold('Привет! Я — URL_checker, бот для анализа сетевой доступности веб-сайтов.')}\n\n"
        f"Я помогаю следить за доступностью ваших сайтов.\n\n"
        f"🚀 {hbold('Что я умею:')}\n"
        f"1️⃣ {hbold('Мгновенная проверка')}: Просто отправь мне одну или несколько url через пробел.\n"
        f"2️⃣ {hbold('Мониторинг')}: Я могу проверять сайты автоматически по расписанию.\n\n"
        f"📜 {hbold('Доступные команды:')}\n"
        f"🔹 /start — Показать это меню\n"
        f"🔹 /periodtest [мин] [URL] — Запустить мониторинг c переодической проверкой\n"
        f"   {hcode('Пример: /periodtest 10 google.com yandex.ru')}\n"
        f"🔹 /stop — Остановить активный мониторинг\n\n"
        f"💡 {hbold('Пример быстрой проверки:')}\n"
        f"{hcode('https://google.com')}\n\n"
        f"Просто отправь ссылку, и начнем!"
    )

    await message.answer(text, parse_mode="HTML")

@dp.message(Command("periodtest"))
async def period_test_handler(message: types.Message):
    chat_id = message.chat.id 
    try:
        time, *urls = message.text.replace("/periodtest","").strip().split()
    except ValueError:
        await message.answer("Неверная команда, вот пример: /periodtest 10 https://google.com")
        return
    if float(time) < 0.5:
        return await message.answer("Слишком часто! Минимум — раз в 0.5 мин.")
    if not urls:
        return await message.answer("Неверная команда, вот пример: /periodtest 10 https://google.com")
    if chat_id in active_checks:
        return await message.answer("У вас уже запущена проверка! Сначала остановите её (команда /stop).")
    await message.answer(f"🚀 Запускаю периодическую проверку каждые {time} минут для {len(urls)} URL...")

    task = asyncio.create_task(period_check(chat_id,time,urls))
    active_checks[chat_id] = task

@dp.message(Command("stop"))
async def stop(message: types.Message):
    chat_id = message.chat.id
    if chat_id in active_checks:
        active_checks[chat_id].cancel()
        del active_checks[chat_id]
        await message.answer("⏹ Мониторинг остановлен.")
    else:
        await message.answer("У вас нет активных проверок.")

@dp.message(Command("check_rkn"))
async def check_rkn_handler(message: types.Message):
    status_msg = await message.answer("📥 Выбираю 20 случайных целей из реестра...")

    try:
        loop = asyncio.get_running_loop()
        ips = await loop.run_in_executor(None, get_random_rkn_ip, RKN_LIST_PATH, 10)

        if not ips:
            return await status_msg.edit_text("❌ Список РКН пуст или не найден.")

        await status_msg.edit_text(f"🔍 Начинаю проверку {len(ips)} случайных ip.")
        results = await asyncio.gather(*[http_check(f"https://{ip}",ip,0) for ip in ips])

        response = f"📊 {hbold('Итог проверки случайных целей:')}\n\n"
        for res in results:
            emoji = "✅" if res.status_label == "Доступен" else "❌"
            response += f"{emoji} {res.url} — {hcode(res.status_label)}\n"

        await status_msg.edit_text(response, parse_mode="HTML")

    except Exception as e:
        await status_msg.edit_text(f"❌ Ошибка при чтении списка: {str(e)}")

@dp.message()
async def check_url_handler(message: types.Message):
    urls = message.text.strip().split()
    status_msg = await message.answer(f"🔍 Проверяю...")
    try:
        analyze = asyncio.gather(*[analyze_availability(one_url) for one_url in urls])
        rf_analyze = fetch_rf_results(urls)
        results, rf_results = await asyncio.gather(analyze,rf_analyze)
        response = ""
        for i, url in enumerate(urls):
            color_emoji = "✅" if results[i].status_label == "Доступен" else "❌"
            if results[i].status_label == "Нас заблокировали": color_emoji = "⚠️"
            response += (
                f"{color_emoji} {hbold('🇪🇺 Результат для:')} {results[i].url}\n"
                f"🌐 {hbold('IP:')} {hcode(results[i].ip or 'N/A')}\n"
                f"📊 {hbold('Статус:')} {results[i].status_label}\n"
                f"⏱ {hbold('Задержка:')} {results[i].latency_ms:.1f}ms\n"
                f"📝 {hbold('Детали:')} {results[i].detail or '—'}\n\n"
            )
            color_emoji = "✅" if rf_results[i].get("status_label") == "Доступен" else "❌"
            if rf_results[i].get("status_label") == "Нас заблокировали": color_emoji = "⚠️"
            response += (
                f"{color_emoji} {hbold('🇷🇺 Результат для:')} {rf_results[i].get('url')}\n"
                f"🌐 {hbold('IP:')} {hcode(rf_results[i].get('ip') or 'N/A')}\n"
                f"📊 {hbold('Статус:')} {rf_results[i].get('status_label')}\n"
                f"⏱ {hbold('Задержка:')} {float(rf_results[i].get('latency_ms') or 0):.1f}ms\n"
                f"📝 {hbold('Детали:')} {rf_results[i].get('detail') or '—'}\n\n"
            )
        await status_msg.edit_text(response, parse_mode="HTML")

    except Exception as e:
        await status_msg.edit_text(f"❗ Ошибка при проверке: {str(e)}")


def get_random_rkn_ip(file_path, sample_size=20):
    with open(file_path, 'r', encoding='utf-8') as f:
        count = sum(1 for _ in f)
    
    if count == 0:
        return []

    target_indices = set(random.sample(range(count), min(sample_size, count)))
    
    ips = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for i, line in enumerate(f):
            if i in target_indices:
                ip = line.strip(";")[0]
                if ip:
                    ips.append(ip)
    return ip


async def period_check(chat_id:int, time:int, urls):
    try:
        while True:
            analyze = asyncio.gather(*[analyze_availability(one_url) for one_url in urls])
            rf_analyze = fetch_rf_results(urls)
            results, rf_results = await asyncio.gather(analyze,rf_analyze)
            response = ""
            for i, url in enumerate(urls):
                color_emoji = "✅" if results[i].status_label == "Доступен" else "❌"
                if results[i].status_label == "Нас заблокировали": color_emoji = "⚠️"
                response += (
                    f"{color_emoji} {hbold('🇪🇺 Результат для:')} {results[i].url}\n"
                    f"🌐 {hbold('IP:')} {hcode(results[i].ip or 'N/A')}\n"
                    f"📊 {hbold('Статус:')} {results[i].status_label}\n"
                    f"⏱ {hbold('Задержка:')} {results[i].latency_ms:.1f}ms\n"
                    f"📝 {hbold('Детали:')} {results[i].detail or '—'}\n\n"
                )
                color_emoji = "✅" if rf_results[i].get("status_label") == "Доступен" else "❌"
                if rf_results[i].get("status_label") == "Нас заблокировали": color_emoji = "⚠️"
                response += (
                    f"{color_emoji} {hbold('🇷🇺 Результат для:')} {rf_results[i].get('url')}\n"
                    f"🌐 {hbold('IP:')} {hcode(rf_results[i].get('ip') or 'N/A')}\n"
                    f"📊 {hbold('Статус:')} {rf_results[i].get('status_label')}\n"
                    f"⏱ {hbold('Задержка:')} {float(rf_results[i].get('latency_ms') or 0):.1f}ms\n"
                    f"📝 {hbold('Детали:')} {rf_results[i].get('detail') or '—'}\n\n"
                )
            await bot.send_message(chat_id, response, parse_mode="HTML")
            await asyncio.sleep(float(time)*60)
    except asyncio.CancelledError:
        logging.info(f"Мониторинг для чата {chat_id} остановлен.")

async def fetch_rf_results(urls: list, timeout: int = 10):
    async with httpx.AsyncClient() as client:
        try:
            payload = {"urls": urls, "timeout": timeout}
            headers = {"X-API-Key": API_KEY}
            
            response = await client.post(WORKER_URL, json=payload, headers=headers, timeout=timeout + 5)
            
            if response.status_code == 200:
                return response.json()
            else:
                return [{"status_label": f"Ошибка РФ: {response.status_code}", "latency_ms": 0} for _ in urls]
        except Exception as e:
            return [{"status_label": "РФ недоступна 🔌", "latency_ms": 0} for _ in urls]


async def main():
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
