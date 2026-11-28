> **English translation draft:** machine-assisted and not fully reviewed. For safety-critical instructions, check the [Russian documentation](DOCS.md).

# DOOODS2 - documentation

DOOODS2 is a local object recognition service for Home Assistant. It works in conjunction with the **DOOODS** integration, which links the service to cameras and provides entities and profile settings. Face detection and face lighting compensation are experimental features.

The documentation refers to the main App **0.1.39**. The available features also depend on the integration version.

## Protecting the Faces page and API

Access to sensitive face APIs requires `doods-auth-key` in a server request or a verified administrative Ingress. The API key is not entered or stored in the browser. The App Page is designed for Supervisor **2026.10.2 or later** with `panel_admin: true` and the standard Supervisor network. With each request to the page and face API, the App checks the installed version through Supervisor; if the check is not available, Ingress access is closed until recovery. Direct server requests with the correct API key continue to work. The dummy page for disabled face detection is retained.

Modifying operations via Ingress are protected by an additional anti-request forgery token that the interface receives on its own. If the page you open reports a CSRF error after you restart the App, refresh the page and try again. Do not put API keys, tokens, or stream addresses in URLs and logs.

The Ingress trust is designed for the standard Supervisor TCP address `172.30.32.2`. In a non-standard network configuration, the page may not open; do not replace the address with proxy headers. When running the ASGI server yourself, you need to disable processing of proxy headers: the substituted `X-Forwarded-For` should not affect the verification of the sender's address. An API key secures access, but HTTP without TLS does not encrypt data on the network. Actual network availability and user roles should be verified on your installation.

## Initial setup

1. Install and launch the DOOODS2 application. When installing for the first time, assembly may take a few minutes.
2. On the **Configuration** tab, check the application settings. By default, the server listens to `0.0.0.0:8080` inside the container; these values ​​are needed for Ingress to work.
3. If `server.auth_key` is left empty, the application creates a random key upon first launch and stores it in the App settings via Supervisor. Specify this key when setting up the DOOODS integration. Don't put the key in the URL or post it in logs or screenshots.
4. Install the DOOODS integration, restart Home Assistant and add it through **Settings → Devices and Services → Add Integration**. Specify the service address and API key, then select cameras and configure processing.
5. Camera profiles and zones are configured through the integration panel. The **faces** page is accessible through Ingress and the application side menu if the faces feature is enabled.

After changing the application settings, save them and restart the App. Changes to face settings are applied after restart.

## Profiles, zones and movement

Profiles allow you to set recognition rules for cameras and highlight zones in the image. In the compatible version of the integration, exclusion masks can be drawn for each zone. An object is excluded from this zone only if its entire bounding box is inside one of its masks. The mask does not apply to other zones.

The motion source can be an external Home Assistant sensor or an RTSP motion detector. Setting up the source and processing modes is done in the integration; Availability depends on camera configuration. The image and detection results are provided by the integration as Home Assistant entities.

## Face recognition

The function is experimental. Its results depend on the quality and size of the face in the frame, lighting and selected thresholds. Similarity is a model estimate, **not a probability of identity**. Don't rely on it as the sole factor for critical activities or access control.

In the **faces** interface you can work with a gallery of reference samples and diagnostics. For recognition, you need to enable the face function and configure the appropriate camera processing. Availability of frames depends on the source and detection settings.

Main parameters of the `face` section:

| Parameter | Purpose and default value |
| --- | --- |
| `enabled` | Enables the faces feature; default `true`. When turned off, the data is not deleted, but access to gallery functions, including import and export, is blocked. |
| `diagnostics_enabled` | Face diagnostics; default `true`. When turned off, recognition continues to work, but new diagnostic frames and logs are not written, and gallery management via the API is closed. Previously saved data is not deleted. The page shows a limited summary without names or images. |
| `max_match_faces` | Maximum number of largest faces compared independently in one frame: 1 to 5, default 3. Increasing this may increase overhead and latency. |
| `yunet_score_threshold` | YuNet face detection confidence threshold: 0.1–1.0, default 0.9. Reducing this may increase the number of finds and false positives. |
| `face_match_threshold` | SFace similarity threshold: 0.1–1.0, default 0.4. Below the threshold, the person is considered unknown. |
| `face_match_min_gap` | Minimum gap to next person: 0.0–0.5, default 0.1. If the separation is insufficient, the result is designated as ambiguous (`ambiguous`). |
| `min_face_width`, `min_face_height` | Minimum face dimensions in pixels for a frame to be included in the diagnostic buffer; default 100 × 100. |

Compatible integration can generate separate `dooods_face_match` events for matches and ambiguous results. Event publishing is enabled in the integration settings; unknown persons do not create such events. An ambiguous result should not be used for unlocking.

### False-match exclusions

In the diagnosis of a frame with a result for a person, expand “This is not this person,” check the face and check the confirmation box. The candidate frame must remain in the buffer. A negative sample is created for the specified person; it can be viewed or deleted in the Samples section of the gallery. Samples and exceptions count towards the overall gallery limit.

Subsequent comparisons between the best candidate and only its negative samples use the common `face_match_threshold`. If the similarity to the exception is not below the threshold, the result becomes `ambiguous` rather than `matched`; another person is not automatically assigned. Decreasing the overall threshold may produce more ambiguous results. The mechanism is experimental and does not guarantee the absence of false matches: test it on correct and false examples. If you change the compensation mode, the comparison may change. Elimination does not remove historical events or matches; manual rechecking updates the candidate frame results, but the log and old copies of matches remain historical.

The schema version 2 gallery backup includes negative embedding and does not include images. Importing version 1 backups is supported; older versions of the App do not understand schema version 2. Before updating, make a backup copy suitable for rollback; do not restore it over new data without checking.

### Face lighting compensation

Aligned face processing before SFace comparison is experimental. The `face.illumination_mode` mode is selected in the App configuration:

- `legacy` - compatibility: the previous switch `face.illumination_compensation` is valid. Its default value is disabled; When updating, the previous behavior is retained.
- `off` - processing is disabled.
- `gamma` - previous processing: bilateral smoothing and gamma.
- `clahe` — CLAHE on the LAB brightness channel (clip limit 1.5, 4 × 4 grid).
- `gamma_clahe` - first gamma, then CLAHE on the LAB brightness channel, without bilateral smoothing.
- `adaptive_gamma` - automatic gamma based on median face brightness (limited to 0.3–0.9).
- `denoise_gamma` - fastNlMeans noise reduction and then gamma.
- `shadows_highlights` - local lightening of shadows while preserving light areas.
- `retinex` - Single-level logarithmic Retinex with limited contrast correction, on top of gamma.
- `multiscale_retinex` - the same with three scales; may put more stress on the processor.

In modes other than `legacy`, the old switch is ignored. YuNet face search uses the original frame; the original images and references are not changed. After changing the setting, restart the App.

- `illumination_threshold` - brightness threshold 0–255, default 60. For any active mode, only faces with median brightness below the threshold are processed; `0` disables processing.
- `illumination_gamma` — gamma 0.3–0.9, default 0.45; used in all gamma modes except `adaptive_gamma`, as well as when `legacy` is enabled. A lower value gives stronger lightening.

The new modes are experimental and have not been tested on real cameras or references. When registering, the embedding is still calculated from the aligned face without compensation; the settings do not recalculate existing reference samples. Check the result on your day and night shots: changing the lighting can either improve or worsen the matches. If necessary, re-select the thresholds. Changes are applied after restarting the App.

Candidate-frame cards show date, time and image. Clicking opens diagnostics: select a face and expand “Add face to gallery.” People are created in the "Gallery" tab.

The diagnostic window contains a separate tab for each saved face. Images are shown in one scrollable row; click on the image to enlarge or download it. Facial data is displayed only if the result is reliably linked; missing data and unlinked results are shown separately. Technical details can be collapsed.

When diagnostics are enabled, the interface can show the original crop, a JPEG copy of the aligned face before compensation, a JPEG approximation of the SFace input after processing, and a reference. Both copies belong to the same detection, are stored in a private limited buffer, and are deleted along with the record; they are not a byte-by-byte copy of the model input. For new entries, the diagnostic also shows a frame and five YuNet landmarks on the original crop; The markup can be downloaded. Older records do not contain these landmarks or pre-compensation images. For older entries and manual rematch results, the SFace input image may be missing.

## Marking and detector

The `doods` section contains settings for the detector and image design:

- `boxes` - frames and labels of objects, their color, thickness, indentation and merging of overlapping frames of the same class. These settings change the display, not the API results or zone checking.
- `regions` - display of zones and areas, color of lines and captions.
- `globals` — diagnostic marking of general thresholds; the list of thresholds is shown at the Debug log level.
- `annotation_labels` - optional JSON dictionary of user signatures by language; the original API labels are not changed.
- `detectors` - list of detectors and their models. By default, the TFLite CPU model with two threads is used. Change model paths, labels, and hardware acceleration only if you have a compatible configuration.

### Diagnose RTSP artifacts

In App settings → "API server" enable **"RTSP artifact diagnostics"** (`server.rtsp_artifact_diagnostics`) and restart the App. By default the feature is disabled. It applies only to RTSP streams launched through the motion gate: each frame selected for comparison is examined before motion is detected. For other sources and regular `/detect` the check is not performed.

In the App log, `RTSP artifact diagnostic (observation only)` messages contain the camera, the number of suspicious and all verified frames, the maximum score, the threshold, and the time of the first and last suspicious frame in UTC. The summary is recorded approximately once every 30 seconds only in case of suspicion, as well as when the flow is normally terminated; During a break or blocking reading, a delay may occur. The summary does not contain the times of individual intermediate frames. This diagnostic does not save snapshots, stream addresses, or keys. For identifiers not in entity name format, `source-hidden` is used.

The test is experimental and may be subject to errors. It analyzes the entire frame, with the exception of small fields around the edges, regardless of zones and masks; artifacts in these fields may be missed. The rating is not the probability of damage. The diagnostics do not discard frames or change motion detection or recognition decisions; If the check fails, it will be disabled for the current thread until it is next run, and frame processing will continue. Decoding and checking run on the RTSP read thread and add overhead; Processing time depends on the device and number of cameras.

Section `logger` controls log detail. In the `server` section, the `metrics` and `trace` parameters are intended for diagnostics; by default they are disabled. `profiles_file` points to the profiles file in the App's persistent data directory; The path should not be changed unless necessary.

## If something doesn't work

- **App does not start:** open the “Log” tab, check the error messages and the correctness of the changed parameters. After changes, restart the App.
- **Integration does not connect:** check that the App is running, the correct address is specified and the same API key is specified in the integration. Do not publish the key when asking for help.
- **No detections:** Check camera and frame availability, motion source settings, selected objects and zones. For masks, make sure that the object's frame does not fall entirely within the exclusion area.
- **No face results:** Make sure `face.enabled` is turned on, camera processing is set, there are suitable references in the gallery, and the face is clearly visible. Check the thresholds and log; The readiness of the models does not in itself confirm the processing of frames.
- **Diagnostic images not displayed:** Check `face.diagnostics_enabled`. When disabled, only a limited summary is displayed; change requires a restart.
- **RTSP does not connect:** check the address and availability of the stream specifically from the application environment. `127.0.0.1` inside a container points to the container itself, not automatically to Home Assistant or the camera.

Report problems to the [project repository](https://github.com/S0ft0r/ha-dooods/issues), attaching a description, integration and App versions and log messages related to the problem without secrets and personal data.
