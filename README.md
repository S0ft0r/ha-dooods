# Установка DOOODS

Русский | [English](README.en.md)

Интеграция: **0.1.31** · основной App: **0.1.38.2**.

В репозитории два компонента, и оба ставятся с одного и того же адреса:

- **интеграция** `custom_components/dooods/` — в Home Assistant, через Marketplace или HACS;
- **приложение** `local_apps/dooods2/` — в магазин приложений Home Assistant.

Адрес репозитория: `https://github.com/S0ft0r/ha-dooods`

---

## Интеграция

### Marketplace (Home Assistant 2026.11 и новее)

1. Открыть ссылку:

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?repository=https%3A%2F%2Fgithub.com%2FS0ft0r%2Fha-dooods&category=Integration&owner=S0ft0r)

2. Home Assistant предложит добавить репозиторий — согласиться.
3. Нажать «Установить».
4. Перезапустить Home Assistant.
5. **Настройки → Устройства и службы → Добавить интеграцию → DOOODS**.

### HACS (2026.10 и старше)

1. **HACS → Интеграции → ⋮ → Пользовательские репозитории**.
2. Вставить `https://github.com/S0ft0r/ha-dooods`, тип — **Integration**, нажать «Добавить».
3. Найти DOOODS в списке и установить.
4. Перезапустить Home Assistant.
5. **Настройки → Устройства и службы → Добавить интеграцию → DOOODS**.


---

## Приложение DOOODS2

1. Открыть ссылку:

[![Open your Home Assistant instance and show the add app repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FS0ft0r%2Fha-dooods)

**или** 

1. **Настройки → Приложения → Магазин приложений**.
2. ⋮ → **Репозитории**.
3. Вставить `https://github.com/S0ft0r/ha-dooods` и нажать «Добавить».
4. В магазине появится раздел **DOOODS** с приложением **DOOODS2**.
5. Установить, запустить, открыть страницу **faces** из бокового меню или через Ingress.

Приложение собирается локально из `Dockerfile` — на Raspberry Pi первая установка занимает несколько минут.


---


## Сторонние компоненты и лицензии

[Уведомления и лицензии сторонних компонентов](THIRD_PARTY_NOTICES.md); [технический аудит и состав базового образа](LICENSE_AUDIT.md). Происхождение файлов YOLOv5 установлено; проверка условий некоторых моделей и полного состава готового образа не завершена; перед распространением требуется дополнительная проверка.

Документация интеграции: [русский](custom_components/dooods/README.md) · [English](custom_components/dooods/README.en.md).

История изменений: [русский](docs/CHANGELOG.md) · [English](docs/CHANGELOG.en.md).

Для новых релизов синхронизируйте записи и заголовки в обоих changelog: автоматический релиз включает русский текст первым, затем английский.
