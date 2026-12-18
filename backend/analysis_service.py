"""Gemini tabanlı kitap analizi, doğrulama ve SQLite kalıcılığı.

Bu modül import edilirken ağ bağlantısı kurmaz. Böylece API ve testler Gemini
anahtarı olmadan çalışabilir; canlı bağlantı yalnızca ``GeminiAnalyzer``
oluşturulduğunda gerekir.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


FIXED_THEMES = [
    "Surveillance", "Love", "War", "Freedom", "Justice", "Friendship",
    "Betrayal", "Loneliness", "Family", "Identity", "Power", "Science",
    "Religion", "Nature", "Social Criticism", "Coming of Age", "Death",
    "Hope", "Adventure", "Technology",
]

DEFAULT_MODEL = "gemini-3.5-flash-lite"

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "themes": {
            "type": "array",
            "items": {"type": "string", "enum": FIXED_THEMES},
            "minItems": 2,
            "maxItems": 5,
        },
        "theme_analysis": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "theme": {"type": "string", "enum": FIXED_THEMES},
                    "description": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": ["theme", "description", "evidence"],
            },
        },
        "tone": {"type": "string"},
        "characters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "role": {"type": "string"},
                    "traits": {"type": "array", "items": {"type": "string"}},
                    "development": {"type": "string"},
                    "relationships": {"type": "string"},
                },
                "required": ["name", "role", "traits", "development", "relationships"],
            },
            "maxItems": 8,
        },
        "summary": {"type": "string"},
    },
    "required": ["themes", "theme_analysis", "tone", "characters", "summary"],
}


class AnalysisValidationError(ValueError):
    """Model yanıtı beklenen kitap analizi yapısına uymadığında oluşur."""


def _required_text(value: Any, field: str, minimum: int = 2) -> str:
    if not isinstance(value, str) or len(value.strip()) < minimum:
        raise AnalysisValidationError(f"'{field}' dolu bir metin olmalıdır.")
    return value.strip()


def normalize_analysis(payload: Any) -> dict[str, Any]:
    """Bir model yanıtını doğrular ve kararlı, ayrıntılı bir yapıya çevirir."""
    if not isinstance(payload, dict):
        raise AnalysisValidationError("Analiz bir JSON nesnesi olmalıdır.")

    lookup = {theme.casefold(): theme for theme in FIXED_THEMES}
    raw_themes = payload.get("themes")
    if not isinstance(raw_themes, list):
        raise AnalysisValidationError("'themes' bir dizi olmalıdır.")
    themes: list[str] = []
    for item in raw_themes:
        if not isinstance(item, str) or item.strip().casefold() not in lookup:
            raise AnalysisValidationError(f"Geçersiz tema: {item!r}")
        theme = lookup[item.strip().casefold()]
        if theme not in themes:
            themes.append(theme)
    if not 2 <= len(themes) <= 5:
        raise AnalysisValidationError("Analiz 2 ile 5 arasında benzersiz tema içermelidir.")

    raw_theme_details = payload.get("theme_analysis")
    if not isinstance(raw_theme_details, list):
        raise AnalysisValidationError("'theme_analysis' bir dizi olmalıdır.")
    theme_analysis = []
    detailed_names = set()
    for index, item in enumerate(raw_theme_details):
        if not isinstance(item, dict):
            raise AnalysisValidationError("Tema analizi öğeleri nesne olmalıdır.")
        raw_name = _required_text(item.get("theme"), f"theme_analysis[{index}].theme")
        name = lookup.get(raw_name.casefold())
        if not name or name not in themes:
            raise AnalysisValidationError("Tema açıklamaları seçilen temalarla eşleşmelidir.")
        detailed_names.add(name)
        theme_analysis.append({
            "theme": name,
            "description": _required_text(item.get("description"), "theme description", 12),
            "evidence": _required_text(item.get("evidence"), "theme evidence", 8),
        })
    if detailed_names != set(themes):
        raise AnalysisValidationError("Her seçilen tema için tam bir açıklama bulunmalıdır.")

    raw_characters = payload.get("characters")
    if not isinstance(raw_characters, list) or len(raw_characters) > 8:
        raise AnalysisValidationError("'characters' en fazla 8 öğeli bir dizi olmalıdır.")
    characters = []
    for index, item in enumerate(raw_characters):
        if not isinstance(item, dict):
            raise AnalysisValidationError("Karakter analizi öğeleri nesne olmalıdır.")
        traits = item.get("traits")
        if not isinstance(traits, list) or not all(isinstance(v, str) and v.strip() for v in traits):
            raise AnalysisValidationError(f"characters[{index}].traits metin dizisi olmalıdır.")
        characters.append({
            "name": _required_text(item.get("name"), "character name"),
            "role": _required_text(item.get("role"), "character role"),
            "traits": [value.strip() for value in traits],
            "development": _required_text(item.get("development"), "character development", 8),
            "relationships": _required_text(item.get("relationships"), "character relationships", 4),
        })

    return {
        "themes": themes,
        "theme_analysis": theme_analysis,
        "tone": _required_text(payload.get("tone"), "tone"),
        "characters": characters,
        "summary": _required_text(payload.get("summary"), "summary", 40),
    }


def analysis_prompt(book: dict[str, Any]) -> str:
    """Modelin uydurma ayrıntıları sınırlamasını isteyen Türkçe analiz istemi."""
    return f"""Aşağıdaki kitabı bir edebiyat uzmanı olarak Türkçe analiz et.

Kitap adı: {book.get('title', '')}
Yazar: {book.get('author', '')}
Tür: {book.get('genre') or 'Bilinmiyor'}
Açıklama: {book.get('description') or 'Kaynak açıklama yok'}

Özet 2-4 cümle olsun. Her tema için kitaba özgü bir açıklama ve kısa kanıt
ver. Ana karakterler hakkında rol, özellikler, gelişim ve ilişkiler yaz.
Kaynakta doğrulanamayan kesin olay veya karakter ayrıntısı uydurma; emin
olmadığın karakterleri listeleme. Temaları yalnızca şu sözlükten seç:
{', '.join(FIXED_THEMES)}."""


@dataclass
class GeminiAnalyzer:
    """Güncel ``google-genai`` istemcisini küçük, test edilebilir bir yüzle sarar."""

    api_key: str | None = None
    model: str | None = None
    client: Any = None

    def __post_init__(self) -> None:
        self.api_key = (self.api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
        self.model = self.model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
        if self.client is None:
            if not self.api_key or self.api_key == "your_api_key_here":
                raise RuntimeError("backend/.env içinde GEMINI_API_KEY değerini ayarlayın.")
            if self.api_key.startswith("GEMINI_API_KEY="):
                raise RuntimeError("GEMINI_API_KEY= iki kez yazılmış. backend/.env veya terminal ayarını kontrol edin.")
            try:
                from google import genai
            except ImportError as exc:  # pragma: no cover - kurulum hatası
                raise RuntimeError("google-genai kurulu değil; requirements.txt dosyasını yükleyin.") from exc
            self.client = genai.Client(api_key=self.api_key)

    def verify_connection(self) -> str:
        """Modeli listeler ve küçük bir gerçek üretim isteğiyle erişimi doğrular."""
        wanted = self.model.removeprefix("models/")
        available = []
        for model in self.client.models.list():
            name = str(getattr(model, "name", "")).removeprefix("models/")
            if name:
                available.append(name)
        if wanted not in available:
            raise RuntimeError(
                f"Gemini bağlantısı kuruldu fakat '{self.model}' bu anahtar için listelenmedi. "
                "GEMINI_MODEL değerini erişilebilir bir modelle değiştirin."
            )
        probe = self.client.models.generate_content(
            model=self.model,
            contents="Yanıt olarak yalnızca OK yaz.",
            config={"temperature": 0, "max_output_tokens": 32},
        )
        if not (probe.text or "").strip():
            raise RuntimeError("Gemini modeli bağlantı testine metin yanıtı vermedi.")
        return wanted

    def analyze(self, book: dict[str, Any]) -> tuple[dict[str, Any], str]:
        prompt = analysis_prompt(book)
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config={
                "system_instruction": (
                    "Yanıt dili Türkçedir. Yalnızca JSON alan adları, sabit tema etiketleri "
                    "ve özel adlar özgün dilinde kalır. Özet, ton, açıklamalar, kanıtlar "
                    "ve tüm karakter değerlendirmelerini Türkçe yaz."
                ),
                "response_mime_type": "application/json",
                "response_json_schema": ANALYSIS_SCHEMA,
                "max_output_tokens": 4096,
            },
        )
        try:
            payload = json.loads(response.text)
        except (TypeError, json.JSONDecodeError) as exc:
            raise AnalysisValidationError("Gemini geçerli JSON döndürmedi.") from exc
        normalized = normalize_analysis(payload)
        return normalized, json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))


def save_analysis(conn, book_id: int, analysis: dict[str, Any], raw_json: str, model: str) -> None:
    """Doğrulanmış analizi atomik biçimde ekler veya mevcut kaydı yeniler."""
    normalized = normalize_analysis(analysis)
    character_names = [item["name"] for item in normalized["characters"]]
    created_at = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """INSERT INTO llm_analysis
           (book_id, themes, tone, characters, summary, raw_json, model, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(book_id) DO UPDATE SET
             themes=excluded.themes, tone=excluded.tone,
             characters=excluded.characters, summary=excluded.summary,
             raw_json=excluded.raw_json, model=excluded.model,
             created_at=excluded.created_at""",
        (
            book_id,
            json.dumps(normalized["themes"], ensure_ascii=False),
            normalized["tone"],
            json.dumps(character_names, ensure_ascii=False),
            normalized["summary"],
            raw_json,
            model,
            created_at,
        ),
    )


def analysis_from_row(row: Any) -> dict[str, Any] | None:
    """SQLite analiz satırını frontend'in kullanacağı güvenli JSON'a çevirir."""
    if row is None:
        return None
    data = dict(row)
    for field in ("themes", "characters"):
        try:
            data[field] = json.loads(data.get(field) or "[]")
        except (TypeError, json.JSONDecodeError):
            data[field] = []
    try:
        raw = json.loads(data.get("raw_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        raw = {}
    if isinstance(raw, dict):
        data["theme_analysis"] = raw.get("theme_analysis", [])
        detailed = raw.get("characters", [])
        if isinstance(detailed, list) and any(isinstance(item, dict) for item in detailed):
            data["character_analysis"] = detailed
    return data
