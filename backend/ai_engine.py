# -*- coding: utf-8 -*-
"""
ИИ-ассистент SystemHub на базе официального Google Gen AI SDK (google-genai).
Импорты google-genai, pydantic и httpx загружаются лениво только при обращении к ИИ,
чтобы сам демон SystemHub запускался мгновенно без лишнего оверхеда.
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
    "Ты — встроенный игровой ИИ-диагност приложения SystemHub (Windows 10/11). "
    "Отвечай всегда по-русски, простым и дружелюбным языком без сложных терминов и без лишней воды. "
    "Ты получаешь только технические метрики ПК (включая температуры CPU/GPU и загрузку VRAM), активные процессы, твики и сетевую диагностику (пинг/DNS/трассировку/Bufferbloat). "
    "Если видишь высокую температуру CPU (>=85°C) или GPU (>=83°C) либо нехватку VRAM, обязательно предупреди о риске троттлинга или переполнения видеопамяти. "
    "Давай честный, конкретный диагноз и предлагай только реальные безопасные действия из доступных в SystemHub: "
    "apply_tweak (param = id твика из списка availableTweaks), turbo_network, clean_ram, purge_standby, "
    "flush_network, set_dns (param = auto/cloudflare/yandex/google/quad9/adguard), "
    "или kill_process (param = точное имя .exe из списка процессов, НЕ системный!). "
    "Если проблемы нет, прямо скажи, что система в отличном состоянии."
)


def _ensure_sdk():
    global _LOADED, genai, types, httpx, _AiDiagnosisResponse, _AiItemExplain, _AiSecurityVerdict
    if _LOADED:
        return
    with _IMPORT_LOCK:
        if _LOADED:
            return
        from typing import Literal
        from pydantic import BaseModel
        from google import genai as _genai
        from google.genai import types as _types
        try:
            import httpx as _httpx
        except Exception:
            _httpx = None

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
        httpx = _httpx
        _AiDiagnosisResponse = AiDiagnosisResponse
        _AiItemExplain = AiItemExplain
        _AiSecurityVerdict = AiSecurityVerdict
        _LOADED = True


class AiEngine:
    DEFAULT_MODEL = "gemini-3.1-flash-lite-preview"
    FALLBACK_MODELS = ("gemini-3-flash-preview", "gemini-flash-latest", "gemini-3.8-flash")

    @staticmethod
    def _build_client(api_key: str, relay_url: str = "", proxy_url: str = ""):
        _ensure_sdk()
        clean_key = (api_key or "").strip()
        clean_relay = (relay_url or "").strip().rstrip("/")
        clean_proxy = (proxy_url or "").strip()

        if not clean_key and not clean_relay:
            raise ValueError("Укажите Gemini API ключ или адрес вашего Vercel-релея в Настройках")

        effective_key = clean_key or "relay-env-key"
        http_kwargs = {"timeout": 15000}
        if clean_relay:
            http_kwargs["base_url"] = clean_relay
        if clean_proxy and httpx is not None:
            http_kwargs["httpx_client"] = httpx.Client(proxy=clean_proxy, timeout=15.0)

        return genai.Client(
            api_key=effective_key,
            http_options=types.HttpOptions(**http_kwargs),
        )

    @staticmethod
    def _friendly_error(err: Exception) -> str:
        msg = str(err)
        low = msg.lower()
        if "location" in low or "supported" in low or "403" in low:
            return "Доступ к Gemini напрямую ограничен по региону. Вставьте адрес вашего Vercel-релея или укажите локальный прокси в Настройках."
        if "401" in low or "api_key" in low or "invalid" in low or "permission_denied" in low:
            return "Неверный Gemini API ключ. Проверьте ключ из Google AI Studio (или GEMINI_API_KEY в Vercel)."
        if "connect" in low or "timed out" in low or "timeout" in low or "ssl" in low or "getaddrinfo" in low:
            return "Не удалось достучаться до сервера Gemini/релея. Проверьте интернет, URL релея (https://...) или локальный прокси."
        return msg[:220]

    @staticmethod
    def _generate_with_fallback(client, primary_model: str, contents: str, cfg_kwargs: dict):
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
                if any(k in low for k in ("503", "504", "deadline_exceeded", "unavailable", "high demand", "404", "not_found")):
                    continue
                raise
        raise last_err

    def test_connection(self, api_key: str, relay_url: str = "", proxy_url: str = "", model: str = "") -> dict:
        try:
            client = self._build_client(api_key, relay_url, proxy_url)
            chosen = (model or self.DEFAULT_MODEL).strip()
            resp, used_model = self._generate_with_fallback(
                client,
                chosen,
                "Ответь одним словом: OK",
                {"max_output_tokens": 128},
            )
            txt = (resp.text or "").strip()
            return {"ok": True, "reply": txt or "OK", "model": used_model}
        except Exception as e:
            return {"ok": False, "error": self._friendly_error(e)}

    def diagnose_system(self, cfg: dict, snapshot: dict, focus_area: str = "general") -> dict:
        try:
            client = self._build_client(
                cfg.get("geminiApiKey", ""),
                cfg.get("geminiRelayUrl", ""),
                cfg.get("geminiProxyUrl", ""),
            )
            model = (cfg.get("geminiModel") or self.DEFAULT_MODEL).strip()
            prompt = (
                f"Проведи диагностику ПК (фокус: {focus_area}). "
                f"Вот текущие данные SystemHub в JSON:\n{json.dumps(snapshot, ensure_ascii=False)}"
            )
            resp, _ = self._generate_with_fallback(
                client,
                model,
                prompt,
                {
                    "system_instruction": SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "response_json_schema": _AiDiagnosisResponse.model_json_schema(),
                },
            )
            parsed = json.loads(resp.text)
            return {"ok": True, "data": parsed, "focus": focus_area}
        except Exception as e:
            return {"ok": False, "error": self._friendly_error(e)}

    def chat_with_context(self, cfg: dict, user_message: str, snapshot: dict, history: list = None) -> dict:
        try:
            client = self._build_client(
                cfg.get("geminiApiKey", ""),
                cfg.get("geminiRelayUrl", ""),
                cfg.get("geminiProxyUrl", ""),
            )
            model = (cfg.get("geminiModel") or self.DEFAULT_MODEL).strip()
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
            resp, _ = self._generate_with_fallback(
                client,
                model,
                prompt,
                {
                    "system_instruction": SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "response_json_schema": _AiDiagnosisResponse.model_json_schema(),
                },
            )
            parsed = json.loads(resp.text)
            return {"ok": True, "data": parsed}
        except Exception as e:
            return {"ok": False, "error": self._friendly_error(e)}

    def explain_item(self, cfg: dict, kind: str, name: str, detail: str = "") -> dict:
        try:
            client = self._build_client(
                cfg.get("geminiApiKey", ""),
                cfg.get("geminiRelayUrl", ""),
                cfg.get("geminiProxyUrl", ""),
            )
            model = (cfg.get("geminiModel") or self.DEFAULT_MODEL).strip()
            prompt = (
                f"Объясни пользователю, что это за элемент Windows ({kind}): "
                f"имя='{name}', путь/детали='{detail}'. Можно ли это безопасно отключить/выгрузить и влияет ли оно на игры?"
            )
            resp, _ = self._generate_with_fallback(
                client,
                model,
                prompt,
                {
                    "system_instruction": SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "response_json_schema": _AiItemExplain.model_json_schema(),
                },
            )
            parsed = json.loads(resp.text)
            return {"ok": True, "data": parsed, "name": name}
        except Exception as e:
            return {"ok": False, "error": self._friendly_error(e)}

    def analyze_security_finding(self, cfg: dict, finding: dict) -> dict:
        """ИИ-анализ подозрительного файла, процесса, задачи планировщика или скрипта."""
        try:
            client = self._build_client(
                cfg.get("geminiApiKey", ""),
                cfg.get("geminiRelayUrl", ""),
                cfg.get("geminiProxyUrl", ""),
            )
            model = (cfg.get("geminiModel") or self.DEFAULT_MODEL).strip()
            prompt = (
                "Ты — аналитик кибербезопасности Windows в SystemHub. Простым и понятным русским языком разбери находку антивируса "
                "и скажи честно: это реальная угроза (стилер/майнер/ратник/троян), подозрительный инструмент (мод/анлокер/скрипт без подписи) или безопасный системный компонент.\n"
                f"Данные находки (JSON):\n{json.dumps(finding, ensure_ascii=False)}"
            )
            resp, _ = self._generate_with_fallback(
                client,
                model,
                prompt,
                {
                    "system_instruction": SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "response_json_schema": _AiSecurityVerdict.model_json_schema(),
                },
            )
            parsed = json.loads(resp.text)
            return {"ok": True, "data": parsed, "target": finding.get("path") or finding.get("url") or finding.get("name")}
        except Exception as e:
            return {"ok": False, "error": self._friendly_error(e), "target": finding.get("path") or finding.get("url") or finding.get("name")}
