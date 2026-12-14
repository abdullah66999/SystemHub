# -*- coding: utf-8 -*-
"""
Гибридный ИИ-ассистент SystemHub:
  1. Работает ИЗ КОРОБКИ без ключа и интернета на любом ПК — встроенный локальный диагност
     анализирует реальные метрики CPU/RAM/GPU/°C/пинг/процессы/твики и даёт готовые кнопки фикса.
  2. Поддерживает внешние нейросети при желании: Google Gemini (прямой / Vercel-релей / прокси),
     OpenAI-совместимые API (Groq, OpenRouter, ProxyAPI) и локальную Ollama.
"""

import json
import threading

_IMPORT_LOCK = threading.Lock()
_LOADED = False
genai = None
types = None
httpx = None
_AiDiagnosisResponse = None
_AiItemExplain = None
_AiSecurityVerdict = None

SYSTEM_PROMPT = (
    "Ты — встроенный игровой ИИ-диагност и Доктор Windows в приложении SystemHub (Windows 10/11). "
    "Отвечай всегда по-русски, простым и дружелюбным языком без сложных терминов и без лишней воды. "
    "Ты получаешь технические метрики ПК (CPU/RAM/Standby/температуры/VRAM), активные процессы, твики, "
    "сетевую диагностику (пинг/DNS/трассировку/Bufferbloat) и реальный журнал сбоев windowsErrorLogs "
    "(appCrashes: вылеты игр/программ с модулем и кодом; systemErrors: сбои драйвера видео nvlddmkm/Display 4101, "
    "Kernel-Power 41, WHEA, ошибки диска disk/ntfs; recentDumps: дампы синих экранов/крашей; commitMemory: файл подкачки). "
    "Если в windowsErrorLogs есть свежие ошибки — обязательно назови конкретную проблему, время, процесс/драйвер и простым языком объясни причину и что нужно сделать. "
    "Если видишь высокую температуру CPU (>=85°C) или GPU (>=83°C) либо нехватку VRAM/файла подкачки — предупреди об этом. "
    "Предлагай реальные безопасные кнопки фикса из списка: "
    "apply_tweak (param = id твика из availableTweaks), turbo_network, clean_ram, purge_standby, flush_network, "
    "set_dns (param = auto/cloudflare/yandex/google/quad9/adguard), kill_process (param = точное имя .exe, НЕ системный!), "
    "fix_gpu_crash (очистка кэша шейдеров GPU при сбоях видеодрайвера/игр), "
    "reset_network_deep (глубокий сброс DNS/Winsock при сетевых ошибках), "
    "repair_system_files (запуск DISM + sfc /scannow при сбоях системных DLL/ОС), "
    "clean_crash_dumps (очистка скопившихся .dmp дампов). "
    "Если проблемы нет, прямо скажи, что по логам и датчикам система чиста."
)

# База знаний по распространённым процессам Windows/игр для мгновенного офлайн-разбора
KNOWN_PROCESS_KB = {
    "svchost.exe": ("Системный хост служб Windows", "keep_running", "Базовый системный процесс Windows, в нём работают десятки системных служб. Закрывать нельзя."),
    "dwm.exe": ("Диспетчер окон рабочего стола (DWM)", "keep_running", "Отвечает за отрисовку окон Windows и плавность интерфейса. Закрывать нельзя."),
    "explorer.exe": ("Проводник Windows", "keep_running", "Панель задач, рабочий стол и окна папок. Закрывать не нужно."),
    "audiodg.exe": ("Аудиодвижок Windows", "keep_running", "Обрабатывает весь звук и микрофон на ПК. Закрывать нельзя."),
    "cs2.exe": ("Counter-Strike 2", "keep_running", "Активная игра. Если вы не в матче — можно закрыть через меню игры."),
    "steam.exe": ("Клиент Steam", "caution", "Нужен для запуска игр и оверлея, но при выключении закроет текущие игры Steam."),
    "steamwebhelper.exe": ("Браузер интерфейса Steam", "safe_to_close", "Отвечает за витрину магазина и новости в Steam; перезапускается сам при необходимости."),
    "discord.exe": ("Голосовой чат Discord", "caution", "Нужен для связи с тиммейтами; если не разговариваете — можно закрыть или отключить оверлей для экономии FPS."),
    "chrome.exe": ("Браузер Google Chrome", "safe_to_close", "Каждая вкладка ест много ОЗУ. Перед запуском тяжёлых игр лучше закрыть лишние окна."),
    "msedge.exe": ("Браузер Microsoft Edge", "safe_to_close", "Держит фоновые процессы и WebView2 в ОЗУ; безопасно выгрузить перед игрой."),
    "yandex.exe": ("Яндекс Браузер", "safe_to_close", "Тяжёлый браузер в фоне, особенно с открытым видео/стримом."),
    "qbittorrent.exe": ("Торрент-клиент qBittorrent", "safe_to_close", "Сильно грузит диск и сеть раздачей — главная причина скачков пинга и фризов в играх."),
    "utorrent.exe": ("Торрент-клиент uTorrent", "safe_to_close", "Создаёт высокую нагрузку на сеть и диск; в катке лучше полностью выгрузить."),
    "onedrive.exe": ("Облако Microsoft OneDrive", "safe_to_close", "Синхронизирует файлы в фоне, может внезапно занять канал интернета и SSD."),
    "overwolf.exe": ("Платформа Overwolf", "safe_to_close", "Часто создаёт оверлеи поверх игр и просаживает 1% Low FPS в шутерах."),
    "wallpaper64.exe": ("Wallpaper Engine (64-bit)", "safe_to_close", "Живые обои на рабочем столе; если не включена пауза на полный экран, отбирают ресурс GPU/VRAM."),
    "wallpaper32.exe": ("Wallpaper Engine", "safe_to_close", "Живые обои на рабочем столе, нагружают видеокарту в фоне."),
    "epicgameslauncher.exe": ("Epic Games Launcher", "safe_to_close", "Часто качает обновления в фоне и крутит интерфейс на GPU; легко закрыть перед игрой."),
    "obs64.exe": ("OBS Studio", "caution", "Записывает или стримит экран. Если запись сейчас не нужна — закрытие вернёт 5–15% GPU/CPU."),
    "vgtray.exe": ("Riot Vanguard Tray", "caution", "Античит Riot (Valorant). Выход из игры с отключённым Vanguard потребует перезагрузки ПК."),
    "faceitclient.exe": ("FACEIT Client", "caution", "Клиент матчей FACEIT; если вы не играете на FACEIT — можно выгрузить."),
    "mchose hub.exe": ("MCHOSE HUB", "safe_to_close", "Фирменная утилита гарнитуры; если используете DeviceHub — смело закрывайте для экономии ОЗУ."),
}


def _ensure_httpx():
    global httpx
    if httpx is None:
        try:
            import httpx as _httpx
            httpx = _httpx
        except Exception:
            httpx = None
    return httpx


def _ensure_sdk():
    global _LOADED, genai, types, _AiDiagnosisResponse, _AiItemExplain, _AiSecurityVerdict
    if _LOADED:
        return
    with _IMPORT_LOCK:
        if _LOADED:
            return
        from typing import Literal
        from pydantic import BaseModel
        from google import genai as _genai
        from google.genai import types as _types
        _ensure_httpx()

        class AiSuggestedAction(BaseModel):
            label: str
            actionType: Literal[
                "apply_tweak",
                "turbo_network",
                "clean_ram",
                "purge_standby",
                "flush_network",
                "set_dns",
                "kill_process",
                "fix_gpu_crash",
                "reset_network_deep",
                "repair_system_files",
                "clean_crash_dumps",
            ]
            param: str
            reason: str

        class AiDiagnosisResponse(BaseModel):
            headline: str
            summary: str
            causes: list[str]
            actions: list[AiSuggestedAction]

        class AiItemExplain(BaseModel):
            title: str
            role: str
            safety: Literal["safe_to_close", "keep_running", "caution"]
            explanation: str

        class AiSecurityVerdict(BaseModel):
            verdict: Literal["malware", "suspicious", "safe"]
            headline: str
            explanation: str
            recommendedAction: Literal["quarantine", "keep", "inspect"]

        genai = _genai
        types = _types
        _AiDiagnosisResponse = AiDiagnosisResponse
        _AiItemExplain = AiItemExplain
        _AiSecurityVerdict = AiSecurityVerdict
        _LOADED = True


class AiEngine:
    DEFAULT_MODEL = "gemini-2.5-flash"
    DEFAULT_RELAY_URL = "https://systemhub-gemini-relay.vercel.app"
    FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-3.1-flash-lite-preview", "gemini-flash-latest")

    @staticmethod
    def _build_gemini_client(api_key: str, relay_url: str = "", proxy_url: str = ""):
        _ensure_sdk()
        clean_key = (api_key or "").strip()
        clean_relay = (relay_url or "").strip().rstrip("/")
        clean_proxy = (proxy_url or "").strip()

        if not clean_key and not clean_relay:
            raise ValueError("Укажите Gemini API ключ или адрес релея")

        effective_key = clean_key or "relay-env-key"
        http_kwargs = {"timeout": 20000}
        if clean_relay:
            http_kwargs["baseUrl"] = clean_relay
        if clean_proxy and httpx is not None:
            http_kwargs["httpxClient"] = httpx.Client(proxy=clean_proxy, timeout=20.0)

        return genai.Client(
            api_key=effective_key,
            http_options=types.HttpOptions(**http_kwargs),
        )

    @staticmethod
    def _friendly_error(err: Exception) -> str:
        msg = str(err)
        low = msg.lower()
        if "location" in low or "supported" in low or "403" in low:
            return "Доступ к Gemini напрямую ограничен в вашем регионе. Укажите Vercel-релей / прокси или переключитесь на OpenAI-совместимый API / Ollama в Настройках."
        if "401" in low or "api_key" in low or "invalid" in low or "permission_denied" in low:
            return "Неверный API ключ. Проверьте ключ в Настройках."
        if "connect" in low or "timed out" in low or "timeout" in low or "ssl" in low or "getaddrinfo" in low:
            return "Нет ответа от сервера ИИ. Проверьте интернет, URL сервера или локальный прокси."
        return msg[:240]

    @staticmethod
    def _generate_gemini(client, primary_model: str, contents: str, cfg_kwargs: dict):
        last_err = None
        candidates = [primary_model] + [m for m in AiEngine.FALLBACK_MODELS if m != primary_model]
        for model_name in candidates:
            try:
                kw = dict(cfg_kwargs)
                if "3" in model_name and "thinking_config" not in kw:
                    kw["thinking_config"] = types.ThinkingConfig(thinking_level="LOW")
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(**kw),
                )
                return resp, model_name
            except Exception as e:
                last_err = e
                low = str(e).lower()
                if "thinking" in low and "thinking_config" in kw:
                    try:
                        kw.pop("thinking_config", None)
                        resp = client.models.generate_content(
                            model=model_name,
                            contents=contents,
                            config=types.GenerateContentConfig(**kw),
                        )
                        return resp, model_name
                    except Exception as e2:
                        last_err = e2
                if any(k in low for k in ("503", "504", "deadline_exceeded", "unavailable", "high demand", "404", "not_found", "400")):
                    continue
                raise
        raise last_err

    @staticmethod
    def _call_openai_compat(base_url: str, api_key: str, model: str, system_prompt: str, user_prompt: str, proxy_url: str = "") -> str:
        hx = _ensure_httpx()
        if hx is None:
            raise RuntimeError("httpx недоступен для OpenAI/Ollama запроса")
        url = (base_url or "http://127.0.0.1:11434/v1").strip().rstrip("/")
        if not url.endswith("/chat/completions"):
            url = url + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if (api_key or "").strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"
        payload = {
            "model": (model or "llama3.1").strip(),
            "messages": [
                {"role": "system", "content": system_prompt + "\nОтвечай строго валидным JSON без Markdown-обёрток."},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.3,
        }
        client_kwargs = {"timeout": 25.0}
        if (proxy_url or "").strip():
            client_kwargs["proxy"] = proxy_url.strip()
        with hx.Client(**client_kwargs) as client:
            r = client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            data = r.json()
            text = data["choices"][0]["message"]["content"].strip()
            if text.startswith("```"):
                text = text.strip("`").lstrip("json").strip()
            return text

    # === ЛОКАЛЬНЫЙ ВСТРОЕННЫЙ ДИАГНОСТ (работает всегда без ключа и без интернета) ===
    @staticmethod
    def _local_diagnose(snapshot: dict, focus_area: str = "general", question: str = "") -> dict:
        m = snapshot.get("metrics") or {}
        g = snapshot.get("gaming") or {}
        net = snapshot.get("networkOverview") or {}
        pings = snapshot.get("lastPingServers") or []
        bb = snapshot.get("lastBufferbloat") or {}
        procs = snapshot.get("topProcesses") or []
        tweaks = snapshot.get("availableTweaks") or []
        tw_map = {t.get("id"): bool(t.get("enabled")) for t in tweaks}

        cpu_pct = float(m.get("cpuPercent") or 0)
        ram_pct = float(m.get("ramPercent") or 0)
        ram_avail = float(m.get("ramAvailGb") or 0)
        standby_mb = int(m.get("standbyRamMb") or 0)
        gpu_obj = m.get("gpu") or {}
        cpu_temp = m.get("cpuTempC") if m.get("cpuTempC") is not None else m.get("cpuTemp")
        gpu_temp = gpu_obj.get("tempC") if gpu_obj.get("tempC") is not None else m.get("gpuTemp")
        vram_pct = gpu_obj.get("vramPercent") if gpu_obj.get("vramPercent") is not None else m.get("gpuVramPct")

        q_low = (question or "").lower()
        effective_focus = focus_area
        if any(w in q_low for w in ("лог", "ошиб", "вылет", "краш", "синий экран", "bsod", "драйвер")):
            effective_focus = "logs"
        elif any(w in q_low for w in ("пинг", "сеть", "инет", "интернет", "dns", "лаг сети", "потер")):
            effective_focus = "network"
        elif any(w in q_low for w in ("фпс", "fps", "игр", "кс", "cs2", "фриз", "статтер", "греет", "темпер")):
            effective_focus = "fps"

        causes = []
        actions = []
        seen_actions = set()

        def add_action(label, action_type, param, reason):
            key = (action_type, param)
            if key in seen_actions or len(actions) >= 4:
                return
            seen_actions.add(key)
            actions.append({"label": label, "actionType": action_type, "param": param, "reason": reason})

        # 1. Температуры и VRAM (универсально для ПК и ноутбуков)
        if cpu_temp is not None and float(cpu_temp) >= 86:
            causes.append(f"Высокая температура CPU ({cpu_temp}°C) — возможен тепловой троттлинг и сброс частот в играх.")
        if gpu_temp is not None and float(gpu_temp) >= 83:
            causes.append(f"Горячая видеокарта ({gpu_temp}°C) — стоит проверить обдув корпуса/кулера и убрать фоновую нагрузку на GPU.")
        if vram_pct is not None and float(vram_pct) >= 90:
            causes.append(f"Видеопамять почти заполнена ({vram_pct}%) — могут появляться подфризы при подгрузке текстур.")

        # 2. ОЗУ и Standby Cache
        if ram_pct >= 80 or ram_avail < 3.0:
            causes.append(f"Высокая загрузка ОЗУ ({ram_pct}%, свободно {ram_avail:.1f} ГБ) — системе тесно, возможен своп на диск.")
            add_action("Очистить ОЗУ", "clean_ram", "", "Мягко освобождает неиспользуемую память процессов и снижает нагрузку.")
        if standby_mb >= 1800:
            causes.append(f"Накопился крупный Standby-кэш ({standby_mb} МБ) — частая причина микрофризов в шутерах.")
            add_action("Сбросить Standby кэш (ISLC)", "purge_standby", "", "Освобождает закешированную память без выгрузки нужных программ.")

        # 3. Прожорливые фоновые процессы и воры FPS
        heavy_bg = [p for p in procs if not p.get("protected") and p.get("name", "").lower() in (
            "qbittorrent.exe", "utorrent.exe", "overwolf.exe", "wallpaper64.exe", "wallpaper32.exe",
            "chrome.exe", "msedge.exe", "yandex.exe", "onedrive.exe", "epicgameslauncher.exe",
        )]
        for hp in heavy_bg[:2]:
            causes.append(f"Фоновый процесс {hp['name']} занимает ~{round(hp.get('ramMb', 0))} МБ и может создавать лаги/фризы.")
            add_action(f"Закрыть {hp['name']}", "kill_process", hp["name"], "Освободит ОЗУ, ядра CPU и снизит фоновые прерывания.")

        if cpu_pct >= 75:
            causes.append(f"Высокая фоновая нагрузка на процессор ({cpu_pct}%).")

        # 4. Сеть, пинг и DNS
        if effective_focus in ("network", "general"):
            if net.get("isWifi"):
                causes.append("ПК подключён по Wi-Fi — возможен джиттер от фонового сканирования сетей Windows.")
            valid_pings = [p.get("avgMs") for p in pings if isinstance(p.get("avgMs"), (int, float))]
            if valid_pings and min(valid_pings) > 65:
                causes.append(f"Повышенный пинг до игровых узлов (минимум {round(min(valid_pings))} мс).")
            grade = bb.get("grade")
            if grade in ("C", "D", "F"):
                causes.append(f"Обнаружен Bufferbloat (оценка {grade}) — пинг проседает под нагрузкой канала.")
            if not tw_map.get("cs2_udp_qos") or effective_focus == "network":
                add_action("Турбо-сеть (QoS + DNS + сброс)", "turbo_network", "", "Активирует игровой приоритет пакетов и обновляет сетевой стек.")
                add_action("Включить Cloudflare DNS (1.1.1.1)", "set_dns", "cloudflare", "Ускоряет резолв игровых серверов.")

        # 5. Игровые твики
        if effective_focus in ("fps", "general"):
            for tid, title in (
                ("power_ultimate", "Схема максимальной производительности"),
                ("disable_game_dvr", "Отключить фоновую запись Game DVR"),
                ("hags_on", "Включить планирование GPU (HAGS)"),
            ):
                if tid in tw_map and not tw_map[tid]:
                    add_action(title, "apply_tweak", tid, "Снижает системную задержку и повышает стабильность 1% Low FPS.")
                    break

        # 6. Реальный разбор системных логов Windows (вылеты, видеодрайвер, WHEA/Kernel-Power, дампы, подкачка)
        logs = snapshot.get("windowsErrorLogs") or {}
        app_crashes = logs.get("appCrashes") or []
        sys_errs = logs.get("systemErrors") or []
        dumps = logs.get("recentDumps") or []
        commit = logs.get("commitMemory") or {}

        if app_crashes:
            c0 = app_crashes[0]
            causes.append(f"В логах Windows зафиксирован вылет приложения ({c0.get('time')}): {c0.get('msg', '')[:120]}")
            add_action("Сбросить кэш шейдеров GPU", "fix_gpu_crash", "", "Убирает битые кэши DirectX/NVIDIA после крашей игр.")
        for se in sys_errs[:2]:
            src = (se.get("source") or "").lower()
            eid = se.get("id")
            if "nvlddmkm" in src or "amdkmdag" in src or "display" in src or eid == 4101:
                causes.append(f"Сбой видеодрайвера в логах ({se.get('time')}): драйвер экрана сбрасывался (TDR). Поможет сброс кэша и обновление драйвера.")
                add_action("Сбросить кэш шейдеров GPU", "fix_gpu_crash", "", "Очищает повреждённый кэш шейдеров видеокарты.")
            elif eid == 41 or "kernel-power" in src:
                causes.append(f"В логах есть критическое выключение Kernel-Power 41 ({se.get('time')}) — проверьте кабель питания/перегрев/разгон.")
            elif any(k in src for k in ("disk", "ntfs", "stornvme")):
                causes.append(f"Обнаружена ошибка диска/SSD в журнале Windows ({se.get('time')}, {se.get('source')}) — сохраните важные файлы и проверьте накопитель.")
            elif "whea" in src:
                causes.append(f"Аппаратная ошибка WHEA ({se.get('time')}) — возможен нестабильный разгон CPU/XMP или перегрев.")
        if dumps:
            total_dmp_mb = round(sum(float(d.get("sizeMb") or 0) for d in dumps), 1)
            causes.append(f"Найдены свежие файлы дампов падений ({len(dumps)} шт., {total_dmp_mb} МБ, последний {dumps[0].get('file')}).")
            add_action("Очистить дампы падений", "clean_crash_dumps", "", "Освобождает место от старых .dmp файлов крашей.")
            add_action("Проверить файлы Windows (SFC/DISM)", "repair_system_files", "", "Восстанавливает повреждённые системные DLL Windows.")
        if commit.get("commitUsedPct", 0) >= 88:
            causes.append(f"Виртуальная память (Commit + подкачка) почти исчерпана ({commit['commitUsedPct']}%) — игры могут вылетать без ошибки.")

        if effective_focus == "logs" and not (app_crashes or sys_errs or dumps):
            add_action("Проверить файлы Windows (SFC/DISM)", "repair_system_files", "", "Глубокая проверка целостности системных файлов ОС.")
            add_action("Сбросить кэш GPU и DNS", "fix_gpu_crash", "", "Профилактический сброс графического кэша перед игрой.")

        if not causes:
            headline = "Система в отличном состоянии"
            summary = (
                f"Локальный ИИ проверил метрики ПК: CPU {cpu_pct}%, ОЗУ {ram_pct}% "
                f"({ram_avail:.1f} ГБ свободно), Standby {standby_mb} МБ"
                + (f", CPU {cpu_temp}°C" if cpu_temp is not None else "")
                + (f", GPU {gpu_temp}°C" if gpu_temp is not None else "")
                + ". Критических узких мест сейчас не найдено."
            )
            if not actions:
                add_action("Профилактическая очистка ОЗУ", "clean_ram", "", "Быстрая уборка фонового кэша перед запуском игры.")
        else:
            headline = (
                "Обнаружены сетевые узкие места" if effective_focus == "network"
                else "Найдены причины просадок и лагов"
            )
            summary = (
                f"Локальный ИИ проанализировал ваш ПК (CPU {cpu_pct}%, ОЗУ {ram_pct}%, "
                f"Standby {standby_mb} МБ) и нашёл {len(causes)} фактор(а), влияющих на стабильность:"
            )

        return {
            "source": "local",
            "headline": headline,
            "summary": summary,
            "causes": causes[:5],
            "actions": actions[:4],
        }

    @staticmethod
    def _local_explain(kind: str, name: str, detail: str = "") -> dict:
        low = (name or "").strip().lower()
        if low in KNOWN_PROCESS_KB:
            title, safety, exp = KNOWN_PROCESS_KB[low]
            return {"source": "local", "title": title, "role": f"Элемент ({kind})", "safety": safety, "explanation": exp}
        d_low = (detail or "").lower()
        if "\\windows\\system32" in d_low or "\\windows\\syswow64" in d_low:
            return {
                "source": "local",
                "title": name,
                "role": "Компонент ОС Windows",
                "safety": "keep_running",
                "explanation": "Файл расположен в системной папке Windows. Без веской причины отключать его не рекомендуется.",
            }
        if "appdata" in d_low or "temp" in d_low:
            return {
                "source": "local",
                "title": name,
                "role": "Пользовательская программа / автозапуск",
                "safety": "caution",
                "explanation": "Запускается из пользовательского каталога AppData. Если вы не пользуетесь этой программой постоянно, её можно убрать из автозапуска.",
            }
        return {
            "source": "local",
            "title": name,
            "role": f"Элемент ({kind})",
            "safety": "caution",
            "explanation": "Стороннее приложение или фоновая служба. Если оно вам не нужно во время игры и на него нет жалоб — можно закрыть или отключить автозапуск.",
        }

    @staticmethod
    def _local_security_verdict(finding: dict) -> dict:
        yara_hits = finding.get("yaraHits") or []
        signed = finding.get("signed")
        path = (finding.get("path") or "").lower()
        if yara_hits:
            return {
                "source": "local",
                "verdict": "suspicious",
                "headline": f"Совпадение по сигнатуре: {yara_hits[0]}",
                "explanation": "Сработал встроенный эвристический/YARA фильтр. Если вы точно не знаете происхождение файла или скачали кряк/чит — лучше отправить в карантин.",
                "recommendedAction": "quarantine",
            }
        if signed is False and ("temp" in path or "appdata" in path or "downloads" in path):
            return {
                "source": "local",
                "verdict": "suspicious",
                "headline": "Неподписанный файл в пользовательской папке",
                "explanation": "Исполняемый файл без цифровой подписи лежит в папке загрузок или временных файлов. Проверьте, скачивали ли вы его сами.",
                "recommendedAction": "inspect",
            }
        return {
            "source": "local",
            "verdict": "safe",
            "headline": "Явных признаков вредоноса не выявлено",
            "explanation": "По локальным эвристикам файл выглядит стандартно. Для глубокого анализа подключите облачный ИИ или проверьте через онлайн-сканер.",
            "recommendedAction": "keep",
        }

    def _has_cloud_config(self, cfg: dict) -> bool:
        prov = (cfg.get("aiProvider") or "auto").lower()
        if prov == "ollama":
            return True
        if prov == "openai":
            return bool((cfg.get("geminiApiKey") or "").strip() and (cfg.get("aiBaseUrl") or "").strip())
        if prov == "auto":
            return True
        return bool((cfg.get("geminiApiKey") or "").strip() or (cfg.get("geminiRelayUrl") or "").strip())

    def _run_gemini_with_fallback(self, cfg: dict, fn):
        """Запускает вызов Gemini; при пустом релее в режиме auto или региональном блоке 403 автоматически идёт через встроенный Vercel-релей."""
        prov = (cfg.get("aiProvider") or "auto").lower()
        api_key = (cfg.get("geminiApiKey") or "").strip()
        relay_url = (cfg.get("geminiRelayUrl") or "").strip()
        proxy_url = (cfg.get("geminiProxyUrl") or "").strip()

        # В режиме auto без прокси сразу используем встроенный Vercel-релей, чтобы не терять время на 403
        if prov == "auto" and not relay_url and not proxy_url:
            relay_url = self.DEFAULT_RELAY_URL

        try:
            client = self._build_gemini_client(api_key, relay_url, proxy_url)
            return fn(client)
        except Exception as e:
            low = str(e).lower()
            # Если выбран gemini напрямую без релея/прокси и регион заблокирован (403) — переключаемся на встроенный релей
            if not relay_url and not proxy_url and ("location" in low or "supported" in low or "403" in low):
                client = self._build_gemini_client(api_key, self.DEFAULT_RELAY_URL, "")
                return fn(client)
            # Если локальный сохранённый ключ устарел (401), в auto-режиме пробуем серверный ключ релея
            if prov == "auto" and api_key and ("401" in low or "api_key" in low or "invalid" in low or "permission_denied" in low):
                eff_relay = relay_url or self.DEFAULT_RELAY_URL
                client = self._build_gemini_client("", eff_relay, "" if eff_relay else proxy_url)
                return fn(client)
            raise

    def _run_cloud_json(self, cfg: dict, prompt: str, schema_cls) -> dict:
        prov = (cfg.get("aiProvider") or "auto").lower()
        api_key = cfg.get("geminiApiKey", "")
        proxy_url = cfg.get("geminiProxyUrl", "")
        base_url = cfg.get("aiBaseUrl", "")
        model = (cfg.get("geminiModel") or self.DEFAULT_MODEL).strip()

        if prov in ("openai", "ollama"):
            eff_url = base_url or ("http://127.0.0.1:11434/v1" if prov == "ollama" else "https://api.groq.com/openai/v1")
            eff_model = model if (prov != "ollama" or "gemini" not in model) else "llama3.1"
            raw = self._call_openai_compat(eff_url, api_key, eff_model, SYSTEM_PROMPT, prompt, proxy_url=proxy_url)
            parsed = json.loads(raw)
            parsed["source"] = "cloud"
            return parsed

        _ensure_sdk()
        resp, _ = self._run_gemini_with_fallback(
            cfg,
            lambda client: self._generate_gemini(
                client,
                model,
                prompt,
                {
                    "system_instruction": SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "response_json_schema": schema_cls.model_json_schema(),
                },
            ),
        )
        parsed = json.loads(resp.text)
        parsed["source"] = "cloud"
        return parsed

    def test_connection(self, cfg_or_key=None, relay_url: str = "", proxy_url: str = "", model: str = "") -> dict:
        cfg = cfg_or_key if isinstance(cfg_or_key, dict) else {
            "aiProvider": "auto",
            "geminiApiKey": cfg_or_key or "",
            "geminiRelayUrl": relay_url,
            "geminiProxyUrl": proxy_url,
            "geminiModel": model or self.DEFAULT_MODEL,
        }
        prov = (cfg.get("aiProvider") or "auto").lower()
        if not self._has_cloud_config(cfg):
            return {
                "ok": True,
                "mode": "local",
                "model": "Локальный ИИ SystemHub (без ключа)",
                "reply": "Локальный ИИ готов к работе без ключа! Для облачного чата укажите Gemini/Groq/Ollama.",
            }
        try:
            if prov in ("openai", "ollama"):
                eff_url = cfg.get("aiBaseUrl") or ("http://127.0.0.1:11434/v1" if prov == "ollama" else "https://api.groq.com/openai/v1")
                chosen = (cfg.get("geminiModel") or ("llama3.1" if prov == "ollama" else "llama-3.3-70b-versatile")).strip()
                txt = self._call_openai_compat(eff_url, cfg.get("geminiApiKey", ""), chosen, "You are helpful.", "Ответь одним словом: OK", cfg.get("geminiProxyUrl", ""))
                return {"ok": True, "mode": "cloud", "reply": txt or "OK", "model": chosen}

            chosen = (cfg.get("geminiModel") or self.DEFAULT_MODEL).strip()
            resp, used_model = self._run_gemini_with_fallback(
                cfg,
                lambda client: self._generate_gemini(client, chosen, "Ответь одним словом: OK", {"max_output_tokens": 64}),
            )
            return {"ok": True, "mode": "cloud", "reply": (resp.text or "").strip() or "OK", "model": used_model}
        except Exception as e:
            return {"ok": False, "error": self._friendly_error(e)}

    def diagnose_system(self, cfg: dict, snapshot: dict, focus_area: str = "general") -> dict:
        if self._has_cloud_config(cfg):
            try:
                _ensure_sdk()
                prompt = (
                    f"Проведи диагностику ПК (фокус: {focus_area}). "
                    f"Вот текущие данные SystemHub в JSON:\n{json.dumps(snapshot, ensure_ascii=False)}"
                )
                parsed = self._run_cloud_json(cfg, prompt, _AiDiagnosisResponse)
                return {"ok": True, "data": parsed, "focus": focus_area}
            except Exception as e:
                if (cfg.get("aiProvider") or "auto").lower() != "auto":
                    return {"ok": False, "error": self._friendly_error(e)}
                local_res = self._local_diagnose(snapshot, focus_area)
                local_res["summary"] = f"Облачный ИИ сейчас недоступен ({self._friendly_error(e)}). Показываю точный локальный разбор:\n" + local_res["summary"]
                return {"ok": True, "data": local_res, "focus": focus_area}
        return {"ok": True, "data": self._local_diagnose(snapshot, focus_area), "focus": focus_area}

    def chat_with_context(self, cfg: dict, user_message: str, snapshot: dict, history: list = None) -> dict:
        if self._has_cloud_config(cfg):
            try:
                _ensure_sdk()
                hist_text = ""
                if history:
                    hist_text = "\nПредыдущий диалог:\n" + "\n".join(
                        f"{'Пользователь' if m.get('role') == 'user' else 'ИИ'}: {m.get('text', '')}"
                        for m in history[-6:]
                    )
                prompt = (
                    f"Вопрос пользователя: {user_message}\n"
                    f"{hist_text}\n\n"
                    f"Актуальное состояние ПК (JSON):\n{json.dumps(snapshot, ensure_ascii=False)}"
                )
                parsed = self._run_cloud_json(cfg, prompt, _AiDiagnosisResponse)
                return {"ok": True, "data": parsed}
            except Exception as e:
                if (cfg.get("aiProvider") or "auto").lower() != "auto":
                    return {"ok": False, "error": self._friendly_error(e)}
        return {"ok": True, "data": self._local_diagnose(snapshot, "general", question=user_message)}

    def explain_item(self, cfg: dict, kind: str, name: str, detail: str = "") -> dict:
        if self._has_cloud_config(cfg):
            try:
                _ensure_sdk()
                prompt = (
                    f"Объясни пользователю, что это за элемент Windows ({kind}): "
                    f"имя='{name}', путь/детали='{detail}'. Можно ли это безопасно отключить/выгрузить и влияет ли оно на игры?"
                )
                parsed = self._run_cloud_json(cfg, prompt, _AiItemExplain)
                return {"ok": True, "data": parsed, "name": name}
            except Exception:
                pass
        return {"ok": True, "data": self._local_explain(kind, name, detail), "name": name}

    def analyze_security_finding(self, cfg: dict, finding: dict) -> dict:
        target = finding.get("path") or finding.get("url") or finding.get("name")
        if self._has_cloud_config(cfg):
            try:
                _ensure_sdk()
                prompt = (
                    "Ты — аналитик кибербезопасности Windows в SystemHub. Простым и понятным русским языком разбери находку антивируса "
                    "и скажи честно: это реальная угроза (стилер/майнер/ратник/троян), подозрительный инструмент (мод/анлокер/скрипт без подписи) или безопасный системный компонент.\n"
                    f"Данные находки (JSON):\n{json.dumps(finding, ensure_ascii=False)}"
                )
                parsed = self._run_cloud_json(cfg, prompt, _AiSecurityVerdict)
                return {"ok": True, "data": parsed, "target": target}
            except Exception:
                pass
        return {"ok": True, "data": self._local_security_verdict(finding), "target": target}
