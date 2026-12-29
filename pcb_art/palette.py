"""Nearest measured colors within a single solder-mask card."""

import numpy as np
from skimage import color

def match_palette(region_lab, regions, original_lab, palette, inherit=None, facial_strokes=None):
    records = palette['records']
    palette_lab = np.asarray([record['lab'] for record in records])
    distance = color.deltaE_ciede2000(region_lab[:, None, :], palette_lab[None, :, :])
    closest = np.argmin(distance, axis=1)
    for region, neighbor in (inherit or {}).items():
        closest[region] = closest[neighbor]
    if facial_strokes:
        solid = np.asarray([i for i, record in enumerate(records)
                            if record['sample_id'] in ('REF-A', 'REF-B', 'REF-C')])
        if solid.size:
            for region, underlying in facial_strokes.items():
                surface = np.median(palette_lab[closest[underlying], 0])
                solid_contrast = solid[palette_lab[solid, 0] <= surface - 12]
                closest[region] = (solid_contrast[distance[region, solid_contrast].argmin()] if solid_contrast.size
                                   else solid[palette_lab[solid, 0].argmin()])
    selected = [records[i] for i in closest]
    rgb = np.rint([record['rgb'] for record in selected]).astype(np.uint8)
    visible = regions >= 0
    pixel_error = color.deltaE_ciede2000(original_lab[visible], palette_lab[closest][regions[visible]])
    stats = dict(
        name=palette['name'], key=palette['key'], version=palette.get('version', 'V2'),
        source_render_sha256=palette['sha256'],
        mean_delta_e=round(float(pixel_error.mean()), 3),
        p90_delta_e=round(float(np.percentile(pixel_error, 90)), 3),
        distinct_colors=len({selected[i]['hex'] for i in np.unique(regions[visible])}),
    )
    if 'artwork_cell_mm' in palette:
        stats['artwork_cell_mm'] = palette['artwork_cell_mm']
    return stats, rgb, selected
