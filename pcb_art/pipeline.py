"""Turn an RGB photo into region labels, flat previews, and exact V2 sample IDs."""

from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from skimage.color import lab2rgb, rgb2lab
from skimage.segmentation import slic

from .palette import match_palette
from .segmentation import merge_regions, region_statistics, to_uint8

ROOT = Path(__file__).resolve().parents[1]
MASKS = ('purple', 'green', 'blue', 'red', 'white', 'yellow', 'black')


@dataclass
class Analysis:
    original: np.ndarray
    partition: np.ndarray
    mapped: np.ndarray
    labels: np.ndarray
    recipes: list
    report: dict


def analyze(image, mask='purple', segments=950, compactness=9, merge_delta_e=6):
    if mask not in MASKS:
        raise ValueError('Choose exactly one V2 solder-mask color.')
    if not 2 <= segments <= 5000 or not .1 <= compactness <= 100 or not 0 <= merge_delta_e <= 30:
        raise ValueError('Segmentation parameters are out of range.')
    if min(image.size) < 2 or image.width * image.height > 24_000_000:
        raise ValueError('Image must have at least 2 pixels on each side and at most 24 MP.')
    photo = ImageOps.exif_transpose(image).convert('RGBA')
    photo.thumbnail((768, 768), Image.Resampling.LANCZOS)
    if min(photo.size) < 2:
        raise ValueError('Image aspect ratio is too extreme.')
    background = Image.new('RGBA', photo.size, 'white')
    rgb = np.asarray(Image.alpha_composite(background, photo).convert('RGB'))
    lab = rgb2lab(rgb)
    initial = slic(rgb, n_segments=segments, compactness=compactness, sigma=.7,
                   convert2lab=True, start_label=0, enforce_connectivity=True)
    labels = merge_regions(initial, lab, merge_delta_e)
    counts, totals = region_statistics(labels, lab)
    means = totals / counts[:, None]
    palette = json.loads((ROOT/'palettes'/f'{mask}.json').read_text(encoding='utf-8'))
    if palette['key'] != mask:
        raise ValueError('The selected palette file contains the wrong solder-mask color.')
    stats, mapped, recipes = match_palette(means, labels, lab, palette)
    region_rgb = to_uint8(lab2rgb(means[None, :, :])[0])
    report = {
        'input_size_wh': list(photo.size),
        'initial_superpixels': int(initial.max())+1,
        'merged_regions': len(counts),
        'parameters': dict(segments=segments, compactness=compactness, merge_delta_e=merge_delta_e),
        'palette': stats,
        'selected_regions': [
            dict(region=i, pixels=int(counts[i]), source_lab=means[i].round(4).tolist(),
                 sample_id=recipe['sample_id'], rendered_hex=recipe['hex'])
            for i, recipe in enumerate(recipes)
        ],
    }
    return Analysis(rgb, region_rgb[labels], mapped[labels], labels, recipes, report)


def save_analysis(analysis, output):
    output.mkdir(parents=True, exist_ok=True)
    for filename, pixels in (
        ('original.png', analysis.original), ('regions.png', analysis.partition),
        ('matched.png', analysis.mapped),
    ):
        Image.fromarray(pixels).save(output / filename)
    (output/'results.json').write_text(
        json.dumps(analysis.report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8',
    )
