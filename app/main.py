import asyncio
import os
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from app.checker import analyze_availability

load_dotenv()
console = Console()

async def main():
    user_file = console.input("[bold blue]Введите путь до файла или нажмите Enter, тогда будет использоваться базовый файл \n[/bold blue]")
    sites_path = user_file if user_file.strip() != "" else os.getenv("SITES_FILE","/code/app/sites.txt")
    timeout = float(os.getenv("TIMEOUT",10.0))

    if not os.path.exists(sites_path):
        console.print(f"[red]Файл не найден: {sites_path}[/red]")
        return

    with open(sites_path, "r", encoding="utf8") as f:
        urls = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    console.print(f"[bold blue]Анализ доступности ресурсов ({len(urls)} шт.)...[/bold blue]")

    tasks = [analyze_availability(url, timeout=timeout) for url in urls]
    results = await asyncio.gather(*tasks)

    table = Table(show_header=True, header_style="bold white")
    table.add_column("URL", width=30)
    table.add_column("IP", width=20)
    table.add_column("Status", width=30)
    table.add_column("Code", width=15, justify="center")
    table.add_column("Задержка", width=15, justify="center")

    for res in results:
        color = "green" if res.status_label == "Доступен" else "red"
        if res.status_label == "Нас заблокировали": color = "yellow"
        if res.status_label == "Домен не найден/нет сети": color = "blue"
        if res.status_label == "Нет ответа на HTTP запрос": color = "white"
        if res.status_label == "Проблема с SSL/SSL сертификатом": color = "white"
        table.add_row(
            res.url,
            res.ip or "N/A",
            f"[{color}]{res.status_label}[/{color}]",
            str(res.status_code) if res.status_code else "—",
            f"{res.latency_ms:.1f}ms" if res.latency_ms > 0 else "—"
        )

    console.print(table)

if __name__ == "__main__":
    asyncio.run(main())
