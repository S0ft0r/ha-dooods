"""Translations for static, non-sensitive face status pages."""
from __future__ import annotations

# Only fixed application text is translated. Person names, IDs, images and
# other user-controlled values must never be passed through this mapping.
_TEXT = {
    "disabled_title": ("Определение лиц отключено — DOOODS2", "Face detection is disabled — DOOODS2"),
    "disabled_heading": ("Определение лиц отключено", "Face detection is disabled"),
    "disabled_description": ("Обработка лиц и галерея сейчас недоступны. Сохранённые данные не удалены.", "Face processing and the gallery are currently unavailable. Saved data has not been deleted."),
    "enable_heading": ("Как включить", "How to enable"),
    "settings_path": ("Настройки → Дополнения → DOOODS2 → Конфигурация", "Settings → Apps → DOOODS2 → Configuration"),
    "disabled_step_one": ("В Home Assistant откройте", "In Home Assistant, open"),
    "face_settings": ("«Настройки распознавания лиц»", "Face recognition settings"),
    "disabled_step_two_prefix": ("В разделе", "Under"),
    "disabled_step_two_enable": ("включите", "enable"),
    "face_detection": ("«Определение лиц»", "Face detection"),
    "save_settings": ("и сохраните настройки.", "and save the settings."),
    "disabled_restart": ("Перезапустите App DOOODS2, затем откройте веб-интерфейс снова.", "Restart the DOOODS2 App, then reopen the web interface."),
    "disabled_api": ("Пока функция отключена, API лиц, экспорт и удаление данных недоступны.", "While this feature is disabled, the face API, export, and deletion are unavailable."),
    "summary_title": ("Диагностика лиц отключена — DOOODS2", "Face diagnostics are disabled — DOOODS2"),
    "summary_heading": ("Диагностика лиц отключена", "Face diagnostics are disabled"),
    "summary_description": ("Распознавание лиц включено. Диагностические кадры, совпадения и журнал не записываются.", "Face recognition is enabled. Diagnostic frames, matches, and logs are not recorded."),
    "model_status": ("Состояние моделей:", "Model status:"),
    "people_count": ("Зарегистрировано людей:", "Registered people:"),
    "sample_count": ("Эталонных образцов:", "Reference samples:"),
    "summary_saved": ("Сохранённые ранее данные не удалены. Управление эталонами и диагностические кадры доступны после включения диагностики.", "Previously saved data has not been deleted. Sample management and diagnostic frames are available after diagnostics are enabled."),
    "summary_enable": ("Как включить диагностику", "How to enable diagnostics"),
    "summary_open": ("Откройте в Home Assistant", "In Home Assistant, open"),
    "face_diagnostics": ("«Диагностика лиц»", "Face diagnostics"),
    "summary_restart": ("Перезапустите App DOOODS2 и снова откройте веб-интерфейс.", "Restart the DOOODS2 App and reopen the web interface."),
    "unavailable": ("Недоступно", "Unavailable"),
    "models_ready": ("Модели готовы", "Models ready"),
    "models_loading": ("Модели загружаются", "Models loading"),
    "models_error": ("Ошибка загрузки моделей", "Model loading failed"),
    "unknown": ("Неизвестно", "Unknown"),
    "unavailable_title": ("Лица недоступны", "Faces unavailable"),
    "unavailable_heading": ("Лица временно недоступны", "Faces are temporarily unavailable"),
    "unavailable_body": ("Проверьте API-ключ и Supervisor версии 2026.10.2 или новее. После проверки обновите страницу.", "Check the API key and Supervisor version 2026.10.2 or newer. Then refresh the page."),
}


def english_requested(accept_language: str) -> bool:
    """Use the browser's first requested language; default to Russian if absent."""
    first = accept_language.split(",", 1)[0].split(";", 1)[0].strip().lower()
    return bool(first) and not (first == "ru" or first.startswith("ru-"))


def localize_stub(page: str, accept_language: str) -> str:
    """Localize fixed text only; summary values are counts or fixed labels."""
    if not english_requested(accept_language):
        return page
    page = page.replace('lang="ru"', 'lang="en"').replace("lang='ru'", "lang='en'")
    for russian, english in sorted(_TEXT.values(), key=lambda pair: len(pair[0]), reverse=True):
        page = page.replace(russian, english)
    return page
