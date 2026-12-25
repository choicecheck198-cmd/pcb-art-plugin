"""StyleAnime Danbooru part segmentation using the authors' BiSeNet checkpoint.

The inference path follows zllrunning/face-parsing.PyTorch. Only the full-resolution
classification head is needed here. No training or backbone download is performed.
"""

from functools import lru_cache
from pathlib import Path
from pickle import UnpicklingError

import numpy as np
from PIL import Image

MODEL = Path(__file__).resolve().parents[1] / 'models/pretrained_anime_parsing.pth'
PART_NAMES = ('background', 'skin', 'l_brow', 'r_brow', 'l_eye', 'r_eye', 'eye_g',
              'l_ear', 'r_ear', 'ear_r', 'nose', 'mouth', 'u_lip', 'l_lip', 'neck',
              'neck_l', 'cloth', 'hair', 'hat')


@lru_cache(maxsize=1)
def load_weights(version):
    import torch
    params = torch.load(MODEL, map_location='cpu', weights_only=True)
    if 'state_dict' in params:
        params = params['state_dict']
    params = {key.removeprefix('module.'): value for key, value in params.items()}
    if params['conv_out.conv_out.weight'].shape[0] != len(PART_NAMES):
        raise ValueError('权重的分类数与 StyleAnime 的 19 类标签不符。')
    return params


def predict(rgb, weights):
    import torch
    from torch.nn import functional as F

    def conv(x, name, stride=1):
        kernel = weights[name + '.weight']
        return F.conv2d(x, kernel, stride=stride, padding=kernel.shape[-1] // 2)

    def norm(x, name):
        return F.batch_norm(x, weights[name+'.running_mean'], weights[name+'.running_var'],
                            weights[name+'.weight'], weights[name+'.bias'], training=False)

    def block(x, name):
        return F.relu(norm(conv(x, name+'.conv'), name+'.bn'))

    def residual(x, name, stride):
        y = F.relu(norm(conv(x, name+'.conv1', stride), name+'.bn1'))
        y = norm(conv(y, name+'.conv2'), name+'.bn2')
        if stride == 2:
            x = norm(conv(x, name+'.downsample.0', stride), name+'.downsample.1')
        return F.relu(x+y)

    def attention(x, name):
        feature = block(x, name+'.conv')
        gate = conv(feature.mean((2, 3), keepdim=True), name+'.conv_atten')
        return feature * norm(gate, name+'.bn_atten').sigmoid()

    def up(x, reference):
        return F.interpolate(x, size=reference.shape[-2:], mode='nearest')

    resized = Image.fromarray(rgb).resize((512, 512), Image.Resampling.BILINEAR)
    pixels = np.asarray(resized, dtype=np.float32) / 255
    pixels -= np.array([.485, .456, .406], dtype=np.float32)
    pixels /= np.array([.229, .224, .225], dtype=np.float32)
    tensor = torch.from_numpy(pixels.transpose(2, 0, 1)[None])
    with torch.inference_mode():
        x = F.relu(norm(conv(tensor, 'cp.resnet.conv1', 2), 'cp.resnet.bn1'))
        x = F.max_pool2d(x, 3, stride=2, padding=1)
        features = []
        for level in range(1, 5):
            prefix = f'cp.resnet.layer{level}'
            x = residual(x, prefix+'.0', 1 if level == 1 else 2)
            x = residual(x, prefix+'.1', 1)
            features.append(x)
        low, medium, high = features[1:]
        context = block(high.mean((2, 3), keepdim=True), 'cp.conv_avg')
        context = attention(high, 'cp.arm32') + context
        context = block(up(context, medium), 'cp.conv_head32')
        context = attention(medium, 'cp.arm16') + context
        context = block(up(context, low), 'cp.conv_head16')
        fused = block(torch.cat((low, context), dim=1), 'ffm.convblk')
        gate = F.relu(conv(fused.mean((2, 3), keepdim=True), 'ffm.conv1'))
        fused = fused * (1 + conv(gate, 'ffm.conv2').sigmoid())
        logits = conv(block(fused, 'conv_out.conv'), 'conv_out.conv_out')
        scores = F.interpolate(logits, size=rgb.shape[:2], mode='bilinear', align_corners=True)
        return scores.argmax(dim=1)[0].numpy().astype(np.uint8)


def parse_parts(rgb):
    if not MODEL.is_file():
        return None
    try:
        weights = load_weights(MODEL.stat().st_mtime_ns)
        return predict(rgb, weights)
    except (ImportError, OSError, RuntimeError, KeyError, ValueError, TypeError, UnpicklingError) as error:
        raise ValueError(f'StyleAnime 人脸解析失败，请检查模型和 PyTorch 环境。{error}') from error
