"""Turn an RGB photo into region labels, flat previews, and exact color-card sample IDs."""

from dataclasses import dataclass
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import binary_dilation
from skimage.color import lab2rgb, rgb2lab
from skimage.segmentation import slic

from .facial_strokes import nose_and_mouth_strokes
from .palette import match_palette
from .segmentation import eye_skin_islands, merge_regions, region_statistics, split_by_part, to_uint8
from .styleanime import PART_NAMES, parse_parts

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
    contour: np.ndarray | None = None
    facial_stroke_regions: tuple[int, ...] = ()
    refined_headwear: np.ndarray | None = None

    def contour_preview(self):
        import cv2
        preview = self.mapped.copy()
        cv2.polylines(preview, [self.contour], True, (62, 29, 104, 255), 2, cv2.LINE_AA)
        return preview


def refine_headwear(lab, labels, parts):
    """Align existing headwear color boundaries with edges in the source image."""
    eye_ids = [PART_NAMES.index(name) for name in ('l_eye', 'r_eye')]
    eye_y, _ = np.nonzero(np.isin(parts, eye_ids))
    hat = (parts == PART_NAMES.index('hat')) & (labels >= 0)
    hat_y, _ = np.nonzero(hat)
    if not eye_y.size or not hat_y.size:
        return None

    top, eye = hat_y.min(), np.percentile(eye_y, 5)
    if eye - top < 16:
        return None
    subject = binary_dilation(hat, iterations=3) & (labels >= 0)
    subject[int(top + .68 * (eye - top)):] = False
    ys, xs = np.nonzero(subject)
    if ys.size < 240:
        return None

    area = (slice(max(0, ys.min()-8), ys.max()+9), slice(max(0, xs.min()-8), xs.max()+9))
    source = lab[area][..., 0].astype(np.float32) / 100
    local = labels[area].copy()
    mask = subject[area]

    def average(arr):
        return cv2.boxFilter(arr, -1, (9, 9))

    mean = average(source)
    variance = np.maximum(average(source*source) - mean*mean, 0)
    best = np.full(source.shape, -np.inf, dtype=np.float32)
    refined = local.copy()
    for region in np.unique(local[mask]):
        seed = (local == region).astype(np.float32)
        seed_mean = average(seed)
        slope = (average(source*seed) - mean*seed_mean) / (variance + .002)
        offset = seed_mean - slope*mean
        score = average(slope)*source + average(offset) + .025*seed
        better = mask & (score > best)
        best[better] = score[better]
        refined[better] = region
    labels[area][mask] = refined[mask]
    return subject


def analyze(image, mask='purple', segments=950, compactness=9, merge_delta_e=6, remove_background=False,
            use_styleanime=True):
    if mask not in MASKS:
        raise ValueError('Choose exactly one solder-mask color.')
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
    parts = parse_parts(rgb) if use_styleanime else None
    face_status = 'disabled'
    if use_styleanime:
        face_status = 'active' if parts is not None else 'missing_weights'
    contour = foreground = None
    if remove_background:
        from .anime import extract_character
        foreground, contour = extract_character(rgb, np.asarray(photo.getchannel('A')))
    lab = rgb2lab(rgb)
    initial = slic(rgb, n_segments=segments, compactness=compactness, sigma=.7,
                   convert2lab=True, start_label=0, enforce_connectivity=True, mask=foreground)
    superpixels = int(initial.max()) + 1
    part_ids = None
    if parts is not None:
        initial, part_ids = split_by_part(initial, parts)
    labels, region_parts = merge_regions(initial, lab, merge_delta_e, part_ids)
    counts, totals = region_statistics(labels, lab)
    means = totals / counts[:, None]
    palette = json.loads((ROOT/'palettes'/f'{mask}.json').read_text(encoding='utf-8'))
    if palette['key'] != mask:
        raise ValueError('The selected palette file contains the wrong solder-mask color.')
    inherit = eye_skin_islands(labels, region_parts, lab, counts) if region_parts is not None else {}
    region_rgb = to_uint8(lab2rgb(means[None, :, :])[0])
    partition = region_rgb[labels]
    refined_headwear = None
    if parts is not None and mask == 'purple':
        refined_headwear = refine_headwear(lab, labels, parts)
        if refined_headwear is not None:
            partition[refined_headwear] = region_rgb[labels[refined_headwear]]
    facial_stroke_regions = {}
    if parts is not None:
        for name, stroke in nose_and_mouth_strokes(rgb, parts):
            stroke &= (labels >= 0) & (labels < len(region_rgb))
            if not stroke.any():
                continue
            region = len(means)
            facial_stroke_regions[region] = labels[stroke]
            means = np.vstack((means, lab[stroke].mean(axis=0)))
            region_parts = np.append(region_parts, PART_NAMES.index(name))
            labels[stroke] = region
    counts = np.bincount(labels[labels >= 0], minlength=len(means))
    stats, mapped, recipes = match_palette(means, labels, lab, palette, inherit, facial_stroke_regions)
    report = {
        'input_size_wh': list(photo.size),
        'initial_superpixels': superpixels,
        'face_parsing': {'model': 'StyleAnime', 'status': face_status},
        'merged_regions': len(counts),
        'parameters': dict(segments=segments, compactness=compactness, merge_delta_e=merge_delta_e),
        'palette': stats,
        'selected_regions': [
            dict(region=i, pixels=int(counts[i]), source_lab=means[i].round(4).tolist(),
                 sample_id=recipe['sample_id'], rendered_hex=recipe['hex'])
            for i, recipe in enumerate(recipes)
        ],
    }
    if region_parts is not None:
        for entry, part in zip(report['selected_regions'], region_parts):
            entry['part'] = PART_NAMES[part]
        report['face_parsing']['parts'] = [PART_NAMES[part] for part in np.unique(region_parts)]
    for region, neighbor in inherit.items():
        report['selected_regions'][region]['palette_blended_with'] = int(neighbor)
    for region in facial_stroke_regions:
        report['selected_regions'][region]['facial_stroke'] = True
    matched = mapped[labels]
    if foreground is not None:
        alpha = foreground.astype(np.uint8) * 255
        partition = np.dstack((partition, alpha))
        matched = np.dstack((matched, alpha))
        report['character'] = dict(model='IS-Net', pixels=int(foreground.sum()),
                                   vertices=len(contour))
    return Analysis(rgb, partition, matched, labels, recipes, report, contour,
                    tuple(facial_stroke_regions), refined_headwear)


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
