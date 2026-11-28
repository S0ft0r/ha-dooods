from typing import List, Literal, Optional, Union
from pydantic import BaseSettings, Extra, Field
from odrpc import MqttDetectRequest

class DoodsDetectorConfig(BaseSettings):
    name: str
    type: str
    modelFile: str
    labelFile: Optional[str]
    labelsStartFromZero: Optional[bool] = False
    hwAccel: Optional[bool] = False
    numThreads: Optional[int] = 2
    class Config:
        extra = Extra.ignore

class DoodsBoxesConfig(BaseSettings):
    enabled: Optional[bool] = True
    showLabels: Optional[bool] = True
    mergeOverlapping: Optional[bool] = True
    boxPaddingPercent: Optional[float] = 0.0
    boxColor: Optional[Union[List[int], str]] = [0, 255, 0]
    boxThickness: Optional[int] = 1
    fontScale: Optional[float] = 1.2
    fontColor: Optional[Union[List[int], str]] = [0, 255, 0]
    fontThickness: Optional[int] = 2

class DoodsRegionsConfig(BaseSettings):
    enabled: Optional[bool] = True
    boxColor: Optional[Union[List[int], str]] = [0, 255, 0]
    boxThickness: Optional[int] = 1
    fontScale: Optional[float] = 1.2
    fontColor: Optional[Union[List[int], str]] = [0, 255, 0]
    fontThickness: Optional[int] = 2

class DoodsGlobalsConfig(BaseSettings):
    enabled: Optional[bool] = True
    fontScale: Optional[float] = 1.2
    fontColor: Optional[Union[List[int], str]] = [0, 255, 0]
    fontThickness: Optional[int] = 2

class DoodsConfig(BaseSettings):
    boxes: Optional[DoodsBoxesConfig] = DoodsBoxesConfig()
    regions: Optional[DoodsRegionsConfig] = DoodsRegionsConfig()
    globals: Optional[DoodsGlobalsConfig] = DoodsGlobalsConfig()
    detectors: List[DoodsDetectorConfig]
    log: Optional[str] = 'detections'
    annotation_labels: Optional[str] = '{}'
    class Config:
        env_prefix = 'doods_'
        extra = Extra.ignore

class LoggerConfig(BaseSettings):
    level: Optional[str] = "info"
    class Config:
        env_prefix = 'logger_'
        extra = Extra.ignore

class ServerConfig(BaseSettings):
    host: Optional[str] = "0.0.0.0"
    port: Optional[int] = 8080
    auth_key: Optional[str] = ''
    profiles_file: Optional[str] = "/data/profiles.json"
    rtsp_artifact_diagnostics: bool = False
    metrics: Optional[bool] = True
    trace: Optional[bool] = False
    class Config:
        env_prefix = 'server_'
        extra = Extra.ignore

class FaceConfig(BaseSettings):
    """Experimental YuNet/SFace settings for the RTSP face pipeline."""

    enabled: bool = True
    diagnostics_enabled: bool = True
    illumination_compensation: bool = False
    illumination_mode: Literal[
        "legacy", "off", "gamma", "clahe", "gamma_clahe", "adaptive_gamma",
        "denoise_gamma", "shadows_highlights", "retinex", "multiscale_retinex",
    ] = "legacy"
    illumination_threshold: int = Field(60, ge=0, le=255)
    illumination_gamma: float = Field(0.45, ge=0.3, le=0.9)
    max_match_faces: int = Field(3, ge=1, le=5)
    yunet_score_threshold: Optional[float] = 0.9
    face_match_threshold: Optional[float] = 0.4
    face_match_min_gap: Optional[float] = 0.1
    face_detection_cameras: Optional[List[str]] = []
    class Config:
        extra = Extra.ignore

class MqttBrokerConfig(BaseSettings):
    host: Optional[str] = 'localhost'
    port: Optional[int] = 1883
    user: Optional[str] = None
    password: Optional[str] = None
    class Config:
        env_prefix = 'mqttbroker_'
        extra = Extra.ignore

class MqttApiConfig(BaseSettings):
    request_topic: Optional[str] = 'doods2/request_topic'
    response_topic: Optional[str] = 'doods2/response_topic'

class MqttConfig(BaseSettings):
    broker: MqttBrokerConfig
    api: Optional[MqttApiConfig]
    requests: Optional[List[MqttDetectRequest]] = []
    metrics: Optional[bool] = True
    class Config:
        env_prefix = 'mqtt_'
        extra = Extra.ignore

class Config(BaseSettings):
    logger: Optional[LoggerConfig] = LoggerConfig()
    server: Optional[ServerConfig] = ServerConfig()
    face: Optional[FaceConfig] = FaceConfig()
    doods: DoodsConfig
    mqtt: Optional[MqttConfig]
    class Config:
        extra = Extra.ignore
