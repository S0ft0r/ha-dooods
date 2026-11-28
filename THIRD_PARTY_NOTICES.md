# Сторонние модели, код и уведомления

Этот документ — инвентаризация, а не подтверждение полной лицензионной совместимости распространяемого Docker-образа. Подробности и ограничения: [технический аудит](LICENSE_AUDIT.md). Исходная лицензия проекта в корне репозитория не заменяет лицензии сторонних компонентов.

## Модели распознавания лиц

Приложение скачивает эти ONNX-файлы из репозиториев OpenCV на Hugging Face при необходимости и проверяет их SHA-256. Файлы моделей не включены непосредственно в исходный код App.

### YuNet

- Файл: `face_detection_yunet_2023mar.onnx`.
- Назначение: обнаружение лиц.
- Источник и описание: https://huggingface.co/opencv/face_detection_yunet/tree/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310
- Лицензия исходного каталога: MIT. Полный текст и copyright Shiqi Yu: [YuNet-MIT.txt](licenses/third-party/YuNet-MIT.txt).
- SHA-256 используемого файла: `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`.

### SFace

- Файл: `face_recognition_sface_2021dec.onnx`.
- Назначение: получение признаков для сопоставления лиц.
- Источник и описание: https://huggingface.co/opencv/face_recognition_sface/tree/3d7082438a6e4551e840c9b2bb60b71e8da4b524
- Лицензия исходного каталога: Apache License 2.0. Полный текст: [SFace-Apache-2.0.txt](licenses/third-party/SFace-Apache-2.0.txt).
- SHA-256 используемого файла: `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79`.
- Согласно описанию модели, SFace предоставлен Yaoyao Zhong, ONNX-конвертация выполнена Chengrui Wang. При проверке перечисленных файлов указанной ревизии отдельный файл `NOTICE` не обнаружен; это не исключает других применимых уведомлений и ограничений.

## Модели объектов в базовом образе

В обеих сборках используется базовый образ `ghcr.io/s0ft0r/doods2-base:ef9632aa`. При проверке слоёв этого тега для `linux/amd64` и `linux/arm64` обнаружены следующие файлы:

| Файл в `/opt/doods/models/` | SHA-256 | Происхождение по совпадению содержимого |
| --- | --- | --- |
| `coco_ssd_mobilenet_v1_1.0_quant.tflite` | `e4b118e5e4531945de2e659742c7c590f7536f8d0ed26d135abcfe83b4779d13` | Совпадает с `detect.tflite` в [архиве TensorFlow](https://storage.googleapis.com/download.tensorflow.org/models/tflite/coco_ssd_mobilenet_v1_1.0_quant_2018_06_29.zip). Это модель по умолчанию. |
| `faster_rcnn_inception_v2_coco_2018_01_28.pb` | `fa2cef2ed0543933f132539bd037fa9b66a73d9a33c660cedf68961a880a068f` | Совпадает с `frozen_inference_graph.pb` в [архиве TensorFlow](https://storage.googleapis.com/download.tensorflow.org/models/object_detection/faster_rcnn_inception_v2_coco_2018_01_28.tar.gz). |

В тех же слоях находятся `coco_labels0.txt` и `coco_labels1.txt`. **Условия распространения именно этих файлов моделей и меток пока не подтверждены по первоисточнику.** Совпадение хеша доказывает совпадение байтов, но само по себе не определяет лицензию. TensorFlow Model Garden указывает Apache 2.0 для некоторых checkpoints и отдельно предупреждает об ограничениях исходных датасетов; нельзя автоматически переносить это утверждение на любые старые модели: https://github.com/tensorflow/models/tree/master/official/vision.

Тег базового образа может измениться; результаты относятся к проверенным манифестам amd64 `sha256:a17769b645c6b8ca3d4667462bbf483fa300c806c8bfd930eb16f1bb56191432` и arm64 `sha256:7f164e9b09dfed10f683ce17c989d47768f8af0ab824b07929adc55e105c124b`. Для обоих манифестов составлены реестры метаданных пакетов и сохранены найденные тексты и уведомления: [аудит](LICENSE_AUDIT.md). Проверка всех вложенных компонентов и конечных образов не завершена.

## Включённый исходный код YOLOv5

Все 21 файла каталога `application/detectors/yolov5/` совпадают с соответствующими файлами [оригинального DOODS2](https://github.com/snowzach/doods2/tree/e077baae3c6e35a9fa1a34e4979e05f1727fe7c9/detectors/yolov5). Это смесь исходных файлов Ultralytics двух периодов: 13 файлов `utils/` совпадают с ревизией от 12 августа 2023 (заголовки AGPL-3.0), а `detect.py` и шесть непустых файлов сегментации — с ревизией от 2 октября 2022 (GPL-3.0 на тот момент). См. [детали сравнения](LICENSE_AUDIT.md). Оригинальный DOODS2 описывает свой каталог YOLOv5 как сокращённый и изменённый для совместимости со старыми моделями.

Upstream изменил лицензию на AGPL-3.0 в апреле 2023 года: [исторический v7.0 — GPL-3.0](https://raw.githubusercontent.com/ultralytics/yolov5/v7.0/LICENSE), [коммит смены на AGPL-3.0](https://github.com/ultralytics/yolov5/commit/34cf749958d2dd3ed1205f6bb07e0f20f6e2372d). Сохранены полные тексты [GPL-3.0](licenses/third-party/YOLOv5-GPL-3.0.txt) и [AGPL-3.0](licenses/third-party/YOLOv5-AGPL-3.0.txt); их наличие не закрывает требования к исходному коду и распространению.

В базовом образе amd64 дополнительно обнаружены пакеты `ultralytics 8.3.165` и `ultralytics-thop 2.0.14` с обозначением AGPL-3.0. Они учитываются отдельно от скопированных файлов YOLOv5; `detectors/yolo.py` импортирует `ultralytics`.

## Другие компоненты и дальнейшая проверка

- Проект основан на [DOODS2](https://github.com/snowzach/doods2), Copyright © 2018 Zach Brown, MIT: [полный текст лицензии](licenses/third-party/DOODS2-MIT.txt). Изменения входят в исходные файлы данного репозитория; их точный перечень для отдельных сторонних файлов требует проверки.

- Шрифт DejaVu Sans поставляется с `application/fonts/LICENSE-DejaVu.txt` внутри обоих App.
- Для системных и Python-пакетов базового образа подготовлены [реестры и архив обнаруженных лицензионных материалов](LICENSE_AUDIT.md). Pillow 11.3.0: [текст лицензий wheel](licenses/third-party/Pillow-11.3.0.txt).
- Копии этого документа, аудита и перечисленных текстов включены в оба контекста сборки; Dockerfile копирует их в `/opt/doods/third-party/`. 

Пользовательские модели и их веса могут иметь собственные лицензии и ограничения. Обработка биометрических данных и права субъектов регулируются отдельно от лицензий ПО.


