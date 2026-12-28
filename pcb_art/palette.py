"""Nearest measured colors within a single solder-mask card."""

import numpy as np
from skimage import color

def match_palette(region_lab, regions, original_lab, palette, inherit=None):
    records = palette['records']
    palette_lab = np.asarray([record['lab'] for record in records])
    distance = color.deltaE_ciede2000(region_lab[:, None, :], palette_lab[None, :, :])
    closest = np.argmin(distance, axis=1)
    for region, neighbor in (inherit or {}).items():
        closest[region] = closest[neighbor]
    selected = [records[i] for i in closest]
    rgb = np.rint([record['rgb'] for record in selected]).astype(np.uint8)
    visible = regions >= 0
    pixel_error = color.deltaE_ciede2000(original_lab[visible], palette_lab[closest][regions[visible]])
    stats = dict(
        name=palette['name'], key=palette['key'], version=palette.get('version', 'V2'),
        source_render_sha256=palette['sha256'],
        mean_delta_e=round(float(pixel_error.mean()), 3),
        p90_delta_e=round(float(np.percentile(pixel_error, 90)), 3),
        distinct_colors=len({record['hex'] for record in selected}),
    )
    if 'artwork_cell_mm' in palette:
        stats['artwork_cell_mm'] = palette['artwork_cell_mm']
    return stats, rgb, selected
