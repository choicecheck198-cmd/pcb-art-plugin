"""Local IS-Net foreground inference and a single closed OpenCV silhouette."""

from functools import lru_cache
import hashlib
from pathlib import Path
import shutil
from urllib.request import urlopen

import cv2
import numpy as np
import onnxruntime as ort

MODEL = Path(__file__).resolve().parents[1] / 'models/isnet-anime.onnx'
URL = 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-anime.onnx'
CHECKSUM = '6f184e756bb3bd901c8849220a83e38e'


def verify_model(path):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'md5').hexdigest() != CHECKSUM:
            raise ValueError('IS-Net 权重校验失败，请重新下载模型。')


def download_model():
    MODEL.parent.mkdir(exist_ok=True)
    if not MODEL.exists():
        temporary = MODEL.with_suffix('.download')
        with urlopen(URL, timeout=120) as source, temporary.open('wb') as dest:
            shutil.copyfileobj(source, dest)
        verify_model(temporary)
        temporary.replace(MODEL)
    verify_model(MODEL)


@lru_cache(maxsize=1)
def session():
    if not MODEL.is_file():
        raise ValueError('缺少 IS-Net 模型，请在工程目录运行 python -m pcb_art.anime。')
    verify_model(MODEL)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    return ort.InferenceSession(str(MODEL), sess_options=options, providers=['CPUExecutionProvider'])


def predict(rgb):
    engine = session()
    height, width = rgb.shape[:2]
    # The rembg IS-Net anime export uses RGB channels and the ImageNet mean.
    pixels = cv2.resize(rgb, (1024, 1024), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
    pixels = pixels / 255 - np.array([.485, .456, .406], dtype=np.float32)
    tensor = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None])
    scores = engine.run(None, {engine.get_inputs()[0].name: tensor})[0][0, 0]
    if not np.isfinite(scores).all() or np.ptp(scores) < 1e-5:
        raise ValueError('未识别到清晰的人物，请换一张图或关闭去背景。')
    scores = (scores - scores.min()) / np.ptp(scores)
    return cv2.resize(scores, (width, height), interpolation=cv2.INTER_LINEAR)


def extract_character(rgb, alpha):
    binary = ((predict(rgb) >= .5) & (alpha > 0)).astype(np.uint8)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise ValueError('未识别到人物，请换一张图或关闭去背景。')
    outer = max(contours, key=cv2.contourArea)
    # Simplify to about 0.15 mm at the 96 mm artwork scale.
    epsilon = max(.5, max(binary.shape) * .15 / 96)
    polygon = cv2.approxPolyDP(outer, epsilon, True).reshape(-1, 2)
    if len(polygon) < 3 or cv2.contourArea(polygon) < 4:
        raise ValueError('人物轮廓过小，请换一张主体更清晰的图片。')
    visible = np.zeros_like(binary)
    cv2.fillPoly(visible, [polygon], 1)
    return (visible & binary).astype(bool), polygon


if __name__ == '__main__':
    download_model()
    print(MODEL)
