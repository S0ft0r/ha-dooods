# Installing DOOODS

English | [Русский](README.md)

Integration: **0.1.31** · stable App: **0.1.38.1**.

The repository contains two components, both installed from the same address:

- The **integration**, `custom_components/dooods/`, in Home Assistant via Marketplace or HACS.
- The **App**, `local_apps/dooods2/`, in the Home Assistant App store.

Repository address: `https://github.com/S0ft0r/ha-dooods`

---

## Integration

### Marketplace (Home Assistant 2026.11 and later)

1. Open the link:

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?repository=https%3A%2F%2Fgithub.com%2FS0ft0r%2Fha-dooods&category=Integration&owner=S0ft0r)

2. Confirm adding the repository when prompted.
3. Select **Install**.
4. Restart Home Assistant.
5. Go to **Settings → Devices & services → Add integration → DOOODS**.

### HACS (2026.10 and earlier)

1. Open **HACS → Integrations → ⋮ → Custom repositories**.
2. Enter `https://github.com/S0ft0r/ha-dooods`, select **Integration** as the type, and add it.
3. Find DOOODS in the list and install it.
4. Restart Home Assistant.
5. Go to **Settings → Devices & services → Add integration → DOOODS**.

---

## DOOODS2 App

1. Open the link:

[![Open your Home Assistant instance and show the add app repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FS0ft0r%2Fha-dooods)

**Or:**

1. Open **Settings → Apps → App store**.
2. Select ⋮ → **Repositories**.
3. Enter `https://github.com/S0ft0r/ha-dooods` and select **Add**.
4. The store will show a **DOOODS** section containing **DOOODS2**.
5. Install and start the App, then open the **faces** page from the sidebar or via Ingress.

The App is built locally from its `Dockerfile`; the first installation may take several minutes on a Raspberry Pi.

---

## Third-party components and licenses

[Third-party notices and licenses](THIRD_PARTY_NOTICES.md); [technical audit and base image inventory](LICENSE_AUDIT.md). The provenance of the YOLOv5 files has been established, but the terms of some models and the complete contents of the final image still need verification before distribution. These linked audit documents are currently in Russian.

Integration documentation: [English](custom_components/dooods/README.en.md) · [Русский](custom_components/dooods/README.md).

Changelog: [English](docs/CHANGELOG.en.md) · [Русский](docs/CHANGELOG.md).

For new releases, keep entries and headings synchronized in both changelogs: the automated release includes Russian first, followed by English.
