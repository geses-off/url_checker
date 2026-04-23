import socket
import asyncio
import httpx
from time import perf_counter
from app.models import CheckResult
import dns.resolver
import ssl
from scapy.all import IP, TCP, sr1
from concurrent.futures import ThreadPoolExecutor

traceroute_executor = ThreadPoolExecutor(max_workers=10)

async def resolve_host(host: str, timeout: float = 2.0):
    """резолвинг домена"""
    loop = asyncio.get_running_loop()
    try:
        info = await asyncio.wait_for(
            loop.getaddrinfo(host, None, family=socket.AF_INET), 
            timeout=timeout
        )
        return info[0][4][0]
    except (asyncio.TimeoutError, socket.gaierror):
        return None

"""
async def get_geoip(ip: str):
    if not ip or any(ip.startswith(pref) for pref in ["192.168.", "10.", "127."]):
        return "Local"
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(f"http://ip-api.com{ip}?fields=status,countryCode,city")
            data = resp.json()
            if data.get("status") == "success":
                return f"{data.get('countryCode')}, {data.get('city')}"
    except: pass
    return "Unknown"
    """

async def check_socket(host: str, port: int = 443, use_ssl: bool = True,timeout: float = 3.0):
    """Проверка доступности порта через сокеты"""
    start = perf_counter()
    ip = await resolve_host(host,2.0)
    if not ip:
        return False, None, 0, "Домен не найден/нет сети"
    ssl_context = ssl.create_default_context() if use_ssl else None
    try:
        conn = asyncio.open_connection(ip, port, ssl=ssl_context, server_hostname=host if use_ssl else None) #обькт корутина, короче обещаю что запущу потом
        reader, writer = await asyncio.wait_for(conn, timeout=timeout)
        writer.close()
        await writer.wait_closed()
        
        latency = (perf_counter() - start) * 1000
        return True, ip, latency, None
    except (ssl.SSLCertVerificationError, ssl.CertificateError) as e:
        return False, ip, 0, f"SSL сертификат недействителен"
    except ssl.SSLError as e:
        return False, ip, 0, f"Проблема с SSL"
    except Exception:
        return False, ip, 0, "Порт закрыт или таймаут"

def _sync_traceroute_logic(target_host, port, max_hops=15):
    """трассировка для запуска в executor"""
    path = []
    for ttl in range(1, max_hops + 1):
        pkt = IP(dst=target_host, ttl=ttl) / TCP(dport=port, flags="S")
        reply = sr1(pkt, verbose=0, timeout=1.0)
        
        if reply is None:
            path.append(None)
        else:
            path.append(reply.src)
            # 0х12 SYN-ACK
            if reply.haslayer(TCP) and reply.getlayer(TCP).flags == 0x12:
                break
    return path

async def run_diagnostics(host: str, port: int):
    """Полная диагностика пути с GeoIP"""
    loop = asyncio.get_running_loop()

    ips = await loop.run_in_executor(traceroute_executor, _sync_traceroute_logic, host, port)
    
    formatted = []
    for i, ip in enumerate(ips, 1):
        if ip is None:
            #formatted.append(f"{i}. ***")
            pass
        else:
            #geo = await get_geoip(ip)
            formatted.append(f"{i}. {ip}")
    return " -> ".join(formatted)

async def analyze_availability(url: str, timeout: float = 5.0) -> CheckResult:
    """Комбинированный анализ: Сначала Сокет, потом HTTP"""
    if url.startswith("https://"):
        use_ssl = True
        port = 443
    elif url.startswith("http://"):
        use_ssl = False
        port = 80
    else:
        url = f"https://{url}"
        use_ssl = True
        port = 443

    host = url.replace("https://", "").replace("http://", "").split("/")[0]
    
    is_up, ip, lat, err = await check_socket(host, port, use_ssl, timeout=timeout)
    
    if not is_up:
        if err == "Домен не найден/нет сети":
            return CheckResult(url=url, ip=ip, status_label="Домен не найден/нет сети", detail=err or "Проблема с сокетом")
        if err in ["SSL сертификат недействителен","Проблема с SSL"]:
            return CheckResult(url=url, ip=ip, status_label="Проблема с SSL/SSL сертификатом", detail=err or "Проблема с сокетом")    

        trace = await run_diagnostics(host,port) if ip != "127.0.0.1" else "---"
        return CheckResult(url=url, ip=ip, status_label=f"Заблокирован/не работает Trace:{trace}", detail=err or "Проблема с сокетом")

    return await http_check(url, ip, lat, timeout)


async def http_check(url: str, ip: str, lat: float, timeout: float = 5.0) -> CheckResult:
    """проверка по HTTP"""
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, verify=False) as client:
        try:
            start = perf_counter()
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            response = await client.get(url, headers=headers)
            
            total_lat = (perf_counter() - start) * 1000 + lat
            
            label = "Доступен"
            if response.status_code in [403, 451]:
                label = "Нас заблокировали"
            elif response.status_code >= 500:
                label = "Ошибка на сервере"
            
            return CheckResult(
                url=url, ip=ip, port_open=True,
                status_code=response.status_code,
                latency_ms=total_lat,
                status_label=label,
                detail=f"HTTP {response.status_code}"
            )
        except Exception as e:
            return CheckResult(
                url=url, ip=ip, port_open=True, 
                status_label="Нет ответа на HTTP запрос", detail=f"Request failed: {str(e)}"
            )