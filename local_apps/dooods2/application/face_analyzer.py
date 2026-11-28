"""Experimental YuNet/SFace processing for RTSP motion-candidate frames.

The HA telemetry remains aggregate-only. When explicitly configured, a private
bounded App store keeps recent face-positive frames/crops and an event log; no
embedding or identity is persisted by this analyzer.
"""

from __future__ import annotations

import hashlib
import logging
import math
import threading
import time
import urllib.request
from collections import OrderedDict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_LOGGER = logging.getLogger("doods.face_analyzer")

_MAX_ANALYSIS_SIDE = 1280
_MAX_CAMERA_STATES = 128
_EMBEDDING_DIMENSION = 128
# SFace (2021dec) на LFW даёт EER около 0.36 по косинусу. Порог 0.7 из
# предыдущей версии пропускал только кадры, почти идентичные эталону.
_DEFAULT_FACE_MATCH_THRESHOLD = 0.4
# Минимальный отрыв лучшего человека от второго, чтобы не путать похожих.
_DEFAULT_FACE_MATCH_MIN_GAP = 0.1
# Сколько лиц на кадре проверять на совпадение (по убыванию площади).
_DEFAULT_MAX_MATCH_FACES = 3
_DEFAULT_YUNET_SCORE_THRESHOLD = 0.9
_MIN_YUNET_SCORE_THRESHOLD = 0.1
_MAX_YUNET_SCORE_THRESHOLD = 1.0


class FaceEmbeddingError(RuntimeError):
    """Safe status code for an explicitly requested gallery enrollment."""

    def __init__(self, code: str) -> None:
        allowed = {"models_not_ready", "invalid_frame", "face_not_found", "face_changed", "embedding_invalid", "feature_failed"}
        self.code = code if code in allowed else "feature_failed"
        super().__init__(self.code)


_MODEL_SPECS: dict[str, dict[str, Any]] = {
    "yunet": {
        "filename": "face_detection_yunet_2023mar.onnx",
        "url": (
            "https://huggingface.co/opencv/face_detection_yunet/resolve/main/"
            "face_detection_yunet_2023mar.onnx?download=true"
        ),
        "sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        "max_bytes": 2 * 1024 * 1024,
    },
    "sface": {
        "filename": "face_recognition_sface_2021dec.onnx",
        "url": (
            "https://huggingface.co/opencv/face_recognition_sface/resolve/main/"
            "face_recognition_sface_2021dec.onnx?download=true"
        ),
        "sha256": "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
        "max_bytes": 64 * 1024 * 1024,
    },
}

_ERROR_CODES = {
    "embedding_invalid",
    "feature_failed",
    "inference_failed",
    "invalid_frame",
    "model_load_failed",
    "unsupported_opencv",
}


class FaceAnalyzer:
    """Run YuNet + SFace on motion candidates and retain bounded alpha diagnostics."""

    def __init__(
        self,
        model_directory: str | Path = "/data/face_models",
        *,
        yunet_score_threshold: float = _DEFAULT_YUNET_SCORE_THRESHOLD,
        face_match_threshold: float = _DEFAULT_FACE_MATCH_THRESHOLD,
        face_match_min_gap: float = _DEFAULT_FACE_MATCH_MIN_GAP,
        face_detection_cameras: list[str] | None = None,
        face_gallery_store: Any = None,
        debug_store: Any = None,
        illumination_compensation: bool = False,
        illumination_mode: str = "legacy",
        illumination_threshold: int = 60,
        illumination_gamma: float = 0.45,
        max_match_faces: int = _DEFAULT_MAX_MATCH_FACES,
    ) -> None:
        """Initialize analyzer and validate the configurable alpha YuNet threshold."""
        self.model_directory = Path(model_directory)
        self.yunet_score_threshold = self._normalize_yunet_score_threshold(
            yunet_score_threshold
        )
        self.face_match_threshold = self._normalize_match_threshold(
            face_match_threshold
        )
        self.face_match_min_gap = self._normalize_match_min_gap(face_match_min_gap)
        # None — фильтр не настроен, анализируются все камеры (поведение по
        # умолчанию). Пустой набор — осознанный выбор «ни одной камеры»,
        # иначе снять выбор в интеграции было бы невозможно.
        self.face_detection_cameras: set[str] | None = (
            None
            if face_detection_cameras is None
            else {
                camera
                for camera in face_detection_cameras
                if isinstance(camera, str)
            }
        )
        self.face_gallery_store = face_gallery_store
        self.debug_store = debug_store
        if illumination_mode not in {
            "legacy", "off", "gamma", "clahe", "gamma_clahe", "adaptive_gamma",
            "denoise_gamma", "shadows_highlights", "retinex", "multiscale_retinex",
        }:
            raise ValueError("Invalid face illumination mode")
        self.illumination_mode = illumination_mode
        self.illumination_compensation = (
            illumination_compensation is True if illumination_mode == "legacy"
            else illumination_mode != "off"
        )
        if (
            isinstance(illumination_threshold, bool)
            or not isinstance(illumination_threshold, int)
            or not 0 <= illumination_threshold <= 255
        ):
            raise ValueError("Invalid face illumination threshold")
        if (
            isinstance(illumination_gamma, bool)
            or not isinstance(illumination_gamma, (int, float))
            or not math.isfinite(illumination_gamma)
            or not 0.3 <= illumination_gamma <= 0.9
        ):
            raise ValueError("Invalid face illumination gamma")
        self.illumination_threshold = illumination_threshold
        self.illumination_gamma = float(illumination_gamma)
        if isinstance(max_match_faces, bool) or not isinstance(max_match_faces, int) or not 1 <= max_match_faces <= 5:
            raise ValueError("max_match_faces must be an integer from 1 to 5")
        self.max_match_faces = max_match_faces
        self._state_lock = threading.RLock()
        self._initialize_lock = threading.Lock()
        self._inference_lock = threading.Lock()
        self._model_state = "loading"
        self._model_error: str | None = None
        self._cv2: Any = None
        self._detector: Any = None
        self._recognizer: Any = None
        self._camera_diagnostics: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def _prepare_match_face(self, aligned_face: Any) -> Any:
        """Optionally improve a dark aligned crop without altering enrollment."""
        if not self.illumination_compensation:
            return aligned_face
        try:
            try:
                from .face_illumination import compensate_face_illumination
            except ImportError:
                from face_illumination import compensate_face_illumination
            return compensate_face_illumination(
                aligned_face,
                threshold=self.illumination_threshold,
                gamma=self.illumination_gamma,
                mode="gamma" if self.illumination_mode == "legacy" else self.illumination_mode,
            )
        except Exception as err:
            # A bad crop or unavailable image processing must not stop matching.
            _LOGGER.warning("Face illumination correction skipped (%s)", type(err).__name__)
            return aligned_face

    def initialize(self) -> None:
        """Download pinned models if needed, verify hashes, and load OpenCV models."""
        with self._initialize_lock:
            with self._state_lock:
                if self._model_state == "ready":
                    return
                self._model_state = "loading"
                self._model_error = None

            try:
                model_paths = {
                    name: self._ensure_model_file(spec)
                    for name, spec in _MODEL_SPECS.items()
                }
                import cv2

                detector_api = getattr(cv2, "FaceDetectorYN", None)
                recognizer_api = getattr(cv2, "FaceRecognizerSF", None)
                detector_factory = getattr(detector_api, "create", None)
                recognizer_factory = getattr(recognizer_api, "create", None)
                if not callable(detector_factory) or not callable(recognizer_factory):
                    raise _FaceModelError("unsupported_opencv")

                detector = detector_factory(
                    str(model_paths["yunet"]),
                    "",
                    (320, 240),
                    self.yunet_score_threshold,
                    0.3,
                    5000,
                )
                recognizer = recognizer_factory(str(model_paths["sface"]), "")
                if detector is None or recognizer is None:
                    raise _FaceModelError("model_load_failed")
            except _FaceModelError as err:
                error_code = err.code
                with self._state_lock:
                    self._model_state = "error"
                    self._model_error = error_code
                _LOGGER.warning(
                    "Experimental face model initialization failed (%s)",
                    error_code,
                )
                return
            except Exception as err:  # Keep the main object-detection API available.
                with self._state_lock:
                    self._model_state = "error"
                    self._model_error = "model_load_failed"
                _LOGGER.warning(
                    "Experimental face model initialization failed (%s)",
                    type(err).__name__,
                )
                return

            with self._state_lock:
                self._cv2 = cv2
                self._detector = detector
                self._recognizer = recognizer
                self._model_state = "ready"
                self._model_error = None
            _LOGGER.info("Experimental YuNet/SFace diagnostics are ready")

    def model_status(self) -> dict[str, Any]:
        """Return model readiness and configuration without biometric material."""
        with self._state_lock:
            return {
                "state": self._model_state,
                "yunet_score_threshold": self.yunet_score_threshold,
                "last_error": self._model_error,
            }

    def snapshot(self, source_id: str) -> dict[str, Any]:
        """Return a camera's latest in-memory diagnostic summary only."""
        with self._state_lock:
            existing = self._camera_diagnostics.get(source_id)
            if existing is not None:
                self._camera_diagnostics.move_to_end(source_id)
                result = dict(existing)
            else:
                result = {
                    "state": self._model_state,
                    "frames_processed_total": 0,
                    "faces_detected": None,
                    "largest_face_width_px": None,
                    "largest_face_height_px": None,
                    "embedding_ready": None,
                    "inference_ms": None,
                    "last_processed_at": None,
                    "last_error": self._model_error,
                }
            return result

    def process(self, frame: Any, source_id: str) -> dict[str, Any]:
        """Analyze one motion-candidate frame and return no biometric payload."""
        # Если список камер для face detection задан, анализировать только их.
        # Остальные камеры получают диагностику без распознавания лиц.
        # Пустой набор — «не анализировать ни одну камеру».
        if (
            self.face_detection_cameras is not None
            and source_id not in self.face_detection_cameras
        ):
            with self._state_lock:
                previous = self._camera_diagnostics.get(source_id, {})
                frame_count = int(previous.get("frames_processed_total", 0)) + 1
            diagnostics = {
                "state": "disabled",
                "frames_processed_total": frame_count,
                "faces_detected": None,
                "largest_face_width_px": None,
                "largest_face_height_px": None,
                "embedding_ready": None,
                "inference_ms": None,
                "last_processed_at": datetime.now(UTC).isoformat(),
                "last_error": None,
            }
            with self._state_lock:
                self._camera_diagnostics[source_id] = diagnostics
                self._camera_diagnostics.move_to_end(source_id)
                while len(self._camera_diagnostics) > _MAX_CAMERA_STATES:
                    self._camera_diagnostics.popitem(last=False)
            return diagnostics

        with self._state_lock:
            if self._model_state != "ready" or self._cv2 is None:
                return self.snapshot(source_id)
            cv2 = self._cv2
            detector = self._detector
            recognizer = self._recognizer
            previous = self._camera_diagnostics.get(source_id, {})
            frame_count = int(previous.get("frames_processed_total", 0)) + 1

        started = time.perf_counter()
        faces_detected: int | None = None
        face_width: int | None = None
        face_height: int | None = None
        embedding_ready: bool | None = None
        face_detections: list[dict[str, Any]] = []
        match_result: dict[str, Any] | None = None
        match_results: list[dict[str, Any]] = []
        successful_faces = 0
        face_errors = 0
        sface_images: dict[int, bytes] = {}
        aligned_images: dict[int, bytes] = {}
        state = "error"
        error_code: str | None = None

        try:
            height, width = self._frame_size(frame)
            if width <= 0 or height <= 0:
                raise _FaceInferenceError("invalid_frame")

            scale = min(1.0, _MAX_ANALYSIS_SIDE / float(max(width, height)))
            if scale < 1.0:
                analysis_width = max(1, round(width * scale))
                analysis_height = max(1, round(height * scale))
                analysis_frame = cv2.resize(
                    frame,
                    (analysis_width, analysis_height),
                    interpolation=cv2.INTER_AREA,
                )
            else:
                analysis_frame = frame
                analysis_width = width
                analysis_height = height

            with self._inference_lock:
                detector.setInputSize((analysis_width, analysis_height))
                _result, detected_faces = detector.detect(analysis_frame)
                rows = list(detected_faces) if detected_faces is not None else []
                faces_detected = len(rows)
                for face_index, face in enumerate(rows):
                    x = round(float(face[0]) * width / analysis_width)
                    y = round(float(face[1]) * height / analysis_height)
                    box_width = max(1, round(float(face[2]) * width / analysis_width))
                    box_height = max(1, round(float(face[3]) * height / analysis_height))
                    raw_score = float(face[-1]) if len(face) >= 15 else None
                    score = (
                        min(1.0, max(0.0, raw_score))
                        if raw_score is not None and math.isfinite(raw_score)
                        else None
                    )
                    # YuNet landmarks are in analysis-frame coordinates. Keep
                    # them only in private diagnostic capture metadata.
                    landmarks = None
                    if self.debug_store is not None and len(face) >= 15:
                        try:
                            points = [
                                {
                                    "x": round(float(face[4 + 2 * i]) * width / analysis_width),
                                    "y": round(float(face[5 + 2 * i]) * height / analysis_height),
                                }
                                for i in range(5)
                            ]
                            if all(-100_000 <= p[axis] <= 100_000 for p in points for axis in ("x", "y")):
                                landmarks = points
                        except (ValueError, OverflowError, TypeError):
                            pass
                    face_detections.append(
                        {
                            "face_index": face_index,
                            "landmarks": landmarks,
                            "bbox": {
                                "x": max(0, x),
                                "y": max(0, y),
                                "width": box_width,
                                "height": box_height,
                            },
                            "score": score,
                        }
                    )
                if not rows:
                    state = "no_face"
                    embedding_ready = False
                else:
                    largest_face = max(
                        rows,
                        key=lambda face: float(face[2]) * float(face[3]),
                    )
                    face_width = max(
                        1,
                        round(float(largest_face[2]) * width / analysis_width),
                    )
                    face_height = max(
                        1,
                        round(float(largest_face[3]) * height / analysis_height),
                    )
                    match_results, successful_faces, face_errors = self._analyze_faces(
                        analysis_frame, rows, scale, started,
                        debug_images=sface_images if self.debug_store is not None else None,
                        aligned_images=aligned_images if self.debug_store is not None else None,
                    )
                    state = "face_detected"
                    embedding_ready = successful_faces > 0
                    match_result = self._best_match(match_results)
        except _FaceInferenceError as err:
            error_code = err.code
            state = "error"
            if faces_detected is None:
                embedding_ready = False
        except Exception as err:
            error_code = "inference_failed"
            state = "error"
            if faces_detected is None:
                embedding_ready = False
            _LOGGER.debug(
                "Experimental face inference failed (%s)",
                type(err).__name__,
            )

        elapsed_ms = max(0.0, (time.perf_counter() - started) * 1000.0)
        diagnostics = {
            "state": state,
            "frames_processed_total": frame_count,
            "faces_detected": faces_detected,
            "largest_face_width_px": face_width,
            "largest_face_height_px": face_height,
            "embedding_ready": embedding_ready,
            "match": match_result,
            "matches": match_results,
            "faces_processed": successful_faces,
            "faces_failed": face_errors,
            "faces_limit": self.max_match_faces,
            "inference_ms": round(elapsed_ms, 2),
            "last_processed_at": datetime.now(UTC).isoformat(),
            "last_error": error_code if error_code in _ERROR_CODES else None,
        }
        with self._state_lock:
            self._camera_diagnostics[source_id] = diagnostics
            self._camera_diagnostics.move_to_end(source_id)
            while len(self._camera_diagnostics) > _MAX_CAMERA_STATES:
                self._camera_diagnostics.popitem(last=False)

        if self.debug_store is not None:
            full_frame_jpeg: bytes | None = None
            face_crops_jpeg: list[bytes] = []
            if face_detections:
                try:
                    full_frame_jpeg, face_crops_jpeg = self._encode_debug_capture(
                        cv2,
                        frame,
                        face_detections,
                    )
                except Exception as err:
                    _LOGGER.debug(
                        "Experimental face capture encoding failed (%s)",
                        type(err).__name__,
                    )
            try:
                self.debug_store.record_result(
                    source_id=source_id,
                    diagnostics=diagnostics,
                    face_detections=face_detections,
                    yunet_score_threshold=self.yunet_score_threshold,
                    full_frame_jpeg=full_frame_jpeg,
                    face_crops_jpeg=face_crops_jpeg,
                    sface_images_jpeg=sface_images,
                    aligned_images_jpeg=aligned_images,
                )
            except Exception as err:
                _LOGGER.warning(
                    "Experimental face-debug event was not queued (%s)",
                    type(err).__name__,
                )
        return dict(diagnostics)

    def _match_feature_against_gallery(
        self,
        feature_list: list[float],
    ) -> dict[str, Any] | None:
        """Сравнить один SFace-эмбеддинг с галереей, агрегируя по людям.

        Сходство считается по каждому образцу, но для решения берётся лучший
        образец каждого человека. Отрыв (gap) считается между лучшим человеком
        и лучшим *другим* человеком: иначе второй по сходству образец того же
        человека давал ложное состояние ambiguous.
        """
        if self.face_gallery_store is None or not feature_list:
            return None
        people = self.face_gallery_store.get_people_with_embeddings()
        if not people:
            return None
        per_person: list[tuple[float, dict[str, Any], Any, int]] = []
        for person in people:
            best_for_person = 0.0
            best_sample_id: Any = None
            best_sample_index = -1
            has_embedding = False
            samples = person.get("samples", []) or []
            for position, sample in enumerate(samples):
                sample_embedding = sample.get("embedding")
                if not sample_embedding:
                    continue
                try:
                    values = [float(value) for value in sample_embedding]
                except (TypeError, ValueError):
                    continue
                has_embedding = True
                similarity = self._cosine_similarity(feature_list, values)
                if similarity > best_for_person or best_sample_id is None:
                    best_for_person = similarity
                    best_sample_id = sample.get("id") or sample.get("sample_id")
                    best_sample_index = position
            # Нулевое сходство — валидный результат, но только если у человека
            # вообще есть эмбеддинги; иначе он не участвует в сравнении.
            if has_embedding:
                per_person.append(
                    (best_for_person, person, best_sample_id, best_sample_index)
                )
        if not per_person:
            return None
        per_person.sort(key=lambda item: item[0], reverse=True)
        best_similarity, best_person, best_sample_id, best_sample_index = per_person[0]
        if len(per_person) > 1:
            second_similarity, second_person = per_person[1][0], per_person[1][1]
            other_name = second_person.get("name")
        else:
            second_similarity, other_name = 0.0, None
        gap = best_similarity - second_similarity
        threshold = float(self.face_match_threshold)
        result: dict[str, Any] = {
            "similarity": round(best_similarity, 4),
            "sface_threshold": round(threshold, 4),
            "sface_best_similarity": round(best_similarity, 4),
            "sface_second_best_similarity": round(second_similarity, 4),
            "sface_similarity_gap": round(gap, 4),
            "sface_min_gap": round(float(self.face_match_min_gap), 4),
            "sface_other_person": other_name,
            "sface_sample_id": best_sample_id,
            "sface_sample_index": best_sample_index,
            "sface_samples_total": len(best_person.get("samples", []) or []),
        }
        if best_similarity < threshold:
            # Кандидат слишком далёк: не раскрываем личность в событии.
            result["state"] = "unknown"
            return result
        result["person_id"] = best_person.get("id")
        result["person_name"] = best_person.get("name")
        negative_scores: list[float] = []
        for sample in best_person.get("negative_samples", []) or []:
            if sample.get("model_id") != "opencv_sface" or sample.get("model_version") != "2021dec":
                continue
            values = sample.get("embedding")
            if not isinstance(values, (list, tuple)) or len(values) != len(feature_list):
                continue
            negative_scores.append(self._cosine_similarity(feature_list, values))
        negative_similarity = max(negative_scores) if negative_scores else None
        conflict = negative_similarity is not None and negative_similarity >= threshold
        if negative_similarity is not None:
            result["negative_similarity"] = round(negative_similarity, 4)
            result["negative_threshold"] = round(threshold, 4)
        if conflict:
            result["ambiguity_reason"] = "negative_sample"
        result["state"] = (
            "matched" if gap >= self.face_match_min_gap and not conflict else "ambiguous"
        )
        return result

    @staticmethod
    def _best_match(matches: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Preserve legacy single-result preference for matched, then similarity."""
        if not matches:
            return None
        return max(
            matches,
            key=lambda match: (
                match.get("state") == "matched",
                float(match.get("similarity") or 0.0),
            ),
        )

    def _analyze_faces(
        self, frame: Any, rows: list[Any], scale: float, started_at: float,
        *, debug_images: dict[int, bytes] | None = None,
        aligned_images: dict[int, bytes] | None = None,
    ) -> tuple[list[dict[str, Any]], int, int]:
        """Analyze up to the configured number of largest faces independently.

        The caller holds the inference lock. A failure for one face does not
        interrupt other faces. Never include embeddings in the return value.
        """
        matches: list[dict[str, Any]] = []
        successful = 0
        failed = 0
        order = sorted(
            range(len(rows)),
            key=lambda index: float(rows[index][2]) * float(rows[index][3]),
            reverse=True,
        )[: self.max_match_faces]
        for index in order:
            row = rows[index]
            try:
                aligned = self._recognizer.alignCrop(frame, row)
                if aligned_images is not None:
                    try:
                        ok, encoded = self._cv2.imencode(".jpg", aligned)
                        if ok:
                            aligned_images[index] = encoded.tobytes()
                    except Exception as err:
                        _LOGGER.debug("Aligned debug image unavailable (%s)", type(err).__name__)
                prepared = self._prepare_match_face(aligned)
                feature = self._recognizer.feature(prepared)
                self._validate_feature(feature)
                if debug_images is not None:
                    try:
                        ok, encoded = self._cv2.imencode(".jpg", prepared)
                        if ok:
                            debug_images[index] = encoded.tobytes()
                    except Exception as err:
                        _LOGGER.debug("SFace debug image unavailable (%s)", type(err).__name__)
                if self.face_gallery_store is None:
                    successful += 1
                    continue
                result = self._match_feature_against_gallery(
                    [float(value) for value in feature.flatten().tolist()]
                )
                if result is not None:
                    result.update(self._yunet_diagnostics(
                        row=row, rows=rows, scale=scale, started_at=started_at
                    ))
                    result["face_index"] = index
                    result["illumination_status"] = (
                        "disabled" if not self.illumination_compensation
                        else "applied" if prepared is not aligned else "not_applied"
                    )
                    matches.append(result)
                successful += 1
            except Exception as err:
                failed += 1
                _LOGGER.debug("Face matching failed for one face (%s)", type(err).__name__)
        return matches, successful, failed

    def match_frame_all(self, frame: Any, source_id: str) -> list[dict[str, Any]]:
        """Independently match detected faces, in descending face-size order."""
        del source_id  # Matching is read-only; the caller owns capture metadata.
        with self._state_lock:
            if self._model_state != "ready" or self._cv2 is None:
                return []
            cv2 = self._cv2
            detector = self._detector

        started = time.perf_counter()
        height, width = self._frame_size(frame)
        if width <= 0 or height <= 0:
            return []
        scale = min(1.0, _MAX_ANALYSIS_SIDE / float(max(width, height)))
        if scale < 1.0:
            analysis_width = max(1, round(width * scale))
            analysis_height = max(1, round(height * scale))
            frame = cv2.resize(frame, (analysis_width, analysis_height), interpolation=cv2.INTER_AREA)
        else:
            analysis_width, analysis_height = width, height
        with self._inference_lock:
            try:
                detector.setInputSize((analysis_width, analysis_height))
                _, detected = detector.detect(frame)
                rows = list(detected) if detected is not None else []
                matches, _, _ = self._analyze_faces(frame, rows, scale, started)
                return matches
            except Exception as err:
                _LOGGER.debug("Face rematch failed (%s)", type(err).__name__)
                return []

    def match_frame(self, frame: Any, source_id: str) -> dict[str, Any] | None:
        """Return the legacy single best result for older callers."""
        return self._best_match(self.match_frame_all(frame, source_id))

    def _yunet_diagnostics(
        self,
        *,
        row: Any,
        rows: list[Any],
        scale: float,
        started_at: float,
    ) -> dict[str, Any]:
        """Scalar YuNet diagnostics for one detected face.

        No embeddings, identity vectors or image bytes leave this method.
        """
        inverse = 1.0 / scale if scale > 0 else 1.0
        score_value: float | None = None
        if len(row) > 14:
            try:
                score_value = round(float(row[14]), 4)
            except (TypeError, ValueError):
                score_value = None
        return {
            "yunet_score_threshold": round(float(self.yunet_score_threshold), 4),
            "yunet_faces_detected": len(rows),
            "yunet_score": score_value,
            "yunet_bbox": {
                "x": round(float(row[0]) * inverse, 1),
                "y": round(float(row[1]) * inverse, 1),
                "width": round(float(row[2]) * inverse, 1),
                "height": round(float(row[3]) * inverse, 1),
            },
            "match_inference_ms": round((time.perf_counter() - started_at) * 1000, 2),
        }

    @staticmethod
    def _encode_debug_capture(
        cv2: Any,
        frame: Any,
        face_detections: list[dict[str, Any]],
    ) -> tuple[bytes, list[bytes]]:
        """Encode one full frame and padded face crops for the private ring buffer."""
        quality = int(getattr(cv2, "IMWRITE_JPEG_QUALITY", 1))
        encode_parameters = [quality, 88]
        success, encoded_frame = cv2.imencode(".jpg", frame, encode_parameters)
        if not success:
            raise ValueError("Could not encode full frame")
        crop_images: list[bytes] = []
        frame_height, frame_width = frame.shape[:2]
        for face in face_detections:
            bbox = face["bbox"]
            x = int(bbox["x"])
            y = int(bbox["y"])
            width = int(bbox["width"])
            height = int(bbox["height"])
            padding_x = max(8, round(width * 0.18))
            padding_y = max(8, round(height * 0.18))
            left = max(0, x - padding_x)
            top = max(0, y - padding_y)
            right = min(frame_width, x + width + padding_x)
            bottom = min(frame_height, y + height + padding_y)
            crop = frame[top:bottom, left:right]
            if getattr(crop, "size", 0) <= 0:
                raise ValueError("Face crop is empty")
            success, encoded_crop = cv2.imencode(".jpg", crop, encode_parameters)
            if not success:
                raise ValueError("Could not encode face crop")
            crop_images.append(encoded_crop.tobytes())
        return encoded_frame.tobytes(), crop_images

    def embedding_from_capture(
        self,
        jpeg_bytes: bytes,
        *,
        expected_bbox: dict[str, int],
        apply_illumination: bool = False,
    ) -> list[float]:
        """Recompute an embedding from a retained frame after explicit user choice."""
        with self._state_lock:
            if self._model_state != "ready" or self._cv2 is None:
                raise FaceEmbeddingError("models_not_ready")
            cv2 = self._cv2
            detector = self._detector
            recognizer = self._recognizer
        try:
            import numpy as np

            if not isinstance(jpeg_bytes, bytes) or not jpeg_bytes.startswith(b"\xff\xd8\xff"):
                raise FaceEmbeddingError("invalid_frame")
            encoded = np.frombuffer(jpeg_bytes, dtype=np.uint8)
            frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
            height, width = self._frame_size(frame)
        except FaceEmbeddingError:
            raise
        except Exception as err:
            raise FaceEmbeddingError("invalid_frame") from err
        if width <= 0 or height <= 0:
            raise FaceEmbeddingError("invalid_frame")

        scale = min(1.0, _MAX_ANALYSIS_SIDE / float(max(width, height)))
        if scale < 1.0:
            analysis_width = max(1, round(width * scale))
            analysis_height = max(1, round(height * scale))
            analysis_frame = cv2.resize(
                frame,
                (analysis_width, analysis_height),
                interpolation=cv2.INTER_AREA,
            )
        else:
            analysis_frame = frame
            analysis_width = width
            analysis_height = height

        with self._inference_lock:
            try:
                detector.setInputSize((analysis_width, analysis_height))
                _result, detected_faces = detector.detect(analysis_frame)
                rows = list(detected_faces) if detected_faces is not None else []
                if not rows:
                    raise FaceEmbeddingError("face_not_found")
                expected = {
                    key: float(expected_bbox[key])
                    for key in ("x", "y", "width", "height")
                }
                best_row = None
                best_iou = 0.0
                for row in rows:
                    current = {
                        "x": float(row[0]) * width / analysis_width,
                        "y": float(row[1]) * height / analysis_height,
                        "width": float(row[2]) * width / analysis_width,
                        "height": float(row[3]) * height / analysis_height,
                    }
                    iou = self._bbox_iou(expected, current)
                    if iou > best_iou:
                        best_iou = iou
                        best_row = row
                if best_row is None or best_iou < 0.2:
                    raise FaceEmbeddingError("face_changed")
                aligned_face = recognizer.alignCrop(analysis_frame, best_row)
                prepared = self._prepare_match_face(aligned_face) if apply_illumination else aligned_face
                feature = recognizer.feature(prepared)
                self._validate_feature(feature)
                return [float(value) for value in feature.flatten().tolist()]
            except FaceEmbeddingError:
                raise
            except _FaceInferenceError as err:
                raise FaceEmbeddingError(err.code) from err
            except Exception as err:
                raise FaceEmbeddingError("feature_failed") from err

    @staticmethod
    def _bbox_iou(first: dict[str, float], second: dict[str, float]) -> float:
        """Calculate overlap of two original-resolution face boxes."""
        left = max(first["x"], second["x"])
        top = max(first["y"], second["y"])
        right = min(first["x"] + first["width"], second["x"] + second["width"])
        bottom = min(first["y"] + first["height"], second["y"] + second["height"])
        intersection = max(0.0, right - left) * max(0.0, bottom - top)
        first_area = max(0.0, first["width"]) * max(0.0, first["height"])
        second_area = max(0.0, second["width"]) * max(0.0, second["height"])
        union = first_area + second_area - intersection
        return intersection / union if union > 0.0 else 0.0

    @staticmethod
    def _normalize_yunet_score_threshold(value: Any) -> float:
        """Accept only a finite threshold in the Home Assistant App schema range."""
        try:
            threshold = float(value)
        except (TypeError, ValueError, OverflowError):
            threshold = _DEFAULT_YUNET_SCORE_THRESHOLD
        if (
            isinstance(value, bool)
            or not math.isfinite(threshold)
            or not _MIN_YUNET_SCORE_THRESHOLD <= threshold <= _MAX_YUNET_SCORE_THRESHOLD
        ):
            _LOGGER.warning(
                "Invalid YuNet score threshold; using default %.1f",
                _DEFAULT_YUNET_SCORE_THRESHOLD,
            )
            return _DEFAULT_YUNET_SCORE_THRESHOLD
        return threshold

    @staticmethod
    def _normalize_match_threshold(value: Any) -> float:
        """Accept only a finite face match threshold in the 0.1–1.0 range."""
        try:
            threshold = float(value)
        except (TypeError, ValueError, OverflowError):
            return _DEFAULT_FACE_MATCH_THRESHOLD
        if (
            isinstance(value, bool)
            or not math.isfinite(threshold)
            or not 0.1 <= threshold <= 1.0
        ):
            _LOGGER.warning(
                "Invalid face match threshold; using default %.2f",
                _DEFAULT_FACE_MATCH_THRESHOLD,
            )
            return _DEFAULT_FACE_MATCH_THRESHOLD
        return threshold

    @staticmethod
    def _normalize_match_min_gap(value: Any) -> float:
        """Accept only a finite minimum similarity gap in the 0.0–0.5 range."""
        try:
            gap = float(value)
        except (TypeError, ValueError, OverflowError):
            return _DEFAULT_FACE_MATCH_MIN_GAP
        if (
            isinstance(value, bool)
            or not math.isfinite(gap)
            or not 0.0 <= gap <= 0.5
        ):
            _LOGGER.warning(
                "Invalid face match min gap; using default %.2f",
                _DEFAULT_FACE_MATCH_MIN_GAP,
            )
            return _DEFAULT_FACE_MATCH_MIN_GAP
        return gap

    @staticmethod
    def _cosine_similarity(first: list[float], second: list[float]) -> float:
        """Cosine similarity between two embedding vectors (0.0–1.0)."""
        if not first or not second or len(first) != len(second):
            return 0.0
        dot = 0.0
        norm_a = 0.0
        norm_b = 0.0
        for a, b in zip(first, second):
            dot += a * b
            norm_a += a * a
            norm_b += b * b
        if norm_a <= 1e-24 or norm_b <= 1e-24:
            return 0.0
        return dot / math.sqrt(norm_a * norm_b)

    def _ensure_model_file(self, spec: dict[str, Any]) -> Path:
        """Return a SHA-256-verified model file, downloading it atomically if absent."""
        self.model_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            self.model_directory.chmod(0o700)
        except OSError:
            pass

        path = self.model_directory / str(spec["filename"])
        expected_hash = str(spec["sha256"])
        if path.is_file() and self._sha256(path) == expected_hash:
            return path
        if path.exists():
            path.unlink()

        temporary_path = path.with_name(f"{path.name}.part")
        if temporary_path.exists():
            temporary_path.unlink()
        digest = hashlib.sha256()
        byte_count = 0
        max_bytes = int(spec["max_bytes"])
        request = urllib.request.Request(
            str(spec["url"]),
            headers={"User-Agent": "DOOODS2F-face-alpha/1"},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                with temporary_path.open("wb") as output:
                    while chunk := response.read(1024 * 1024):
                        byte_count += len(chunk)
                        if byte_count > max_bytes:
                            raise _FaceModelError("model_load_failed")
                        digest.update(chunk)
                        output.write(chunk)
            if digest.hexdigest() != expected_hash:
                raise _FaceModelError("model_load_failed")
            try:
                temporary_path.chmod(0o600)
            except OSError:
                pass
            temporary_path.replace(path)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise
        return path

    @staticmethod
    def _sha256(path: Path) -> str:
        """Hash a model incrementally without loading the full model into memory."""
        digest = hashlib.sha256()
        with path.open("rb") as model_file:
            while chunk := model_file.read(1024 * 1024):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _frame_size(frame: Any) -> tuple[int, int]:
        """Return height and width from an OpenCV-style frame array."""
        shape = getattr(frame, "shape", None)
        if not isinstance(shape, tuple) or len(shape) < 2:
            raise _FaceInferenceError("invalid_frame")
        try:
            return int(shape[0]), int(shape[1])
        except (TypeError, ValueError, OverflowError) as err:
            raise _FaceInferenceError("invalid_frame") from err

    @staticmethod
    def _validate_feature(feature: Any) -> None:
        """Check SFace output shape/finiteness without retaining its values."""
        if feature is None:
            raise _FaceInferenceError("feature_failed")
        try:
            flat_feature = feature.flatten()
            values = flat_feature.tolist()
            if len(values) != _EMBEDDING_DIMENSION:
                raise _FaceInferenceError("embedding_invalid")
            if any(not math.isfinite(float(value)) for value in values):
                raise _FaceInferenceError("embedding_invalid")
        except _FaceInferenceError:
            raise
        except Exception as err:
            raise _FaceInferenceError("embedding_invalid") from err


class _FaceModelError(RuntimeError):
    """Internal non-sensitive model initialization status."""

    def __init__(self, code: str) -> None:
        self.code = code if code in _ERROR_CODES else "model_load_failed"
        super().__init__(self.code)


class _FaceInferenceError(RuntimeError):
    """Internal non-sensitive frame-processing status."""

    def __init__(self, code: str) -> None:
        self.code = code if code in _ERROR_CODES else "inference_failed"
        super().__init__(self.code)
