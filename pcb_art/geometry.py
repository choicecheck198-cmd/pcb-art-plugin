"""Rasterize V2 physical recipes and merge raster runs into EDA vector rectangles."""

import numpy as np
from scipy.ndimage import maximum_filter

GRID_MM = .02
MARGIN_MM = 2
ART_MM = 96
BOARD_MM = 100
CELL_PIXELS = 24
LAYERS = ('TOP', 'TOP_SOLDER_MASK', 'TOP_SILKSCREEN', 'BOTTOM', 'BOTTOM_SOLDER_MASK')
MATERIALS = dict(A=(), B=(0,), C=(1,), D=(0, 1), E=(2,), F=(0, 2), G=(1, 2),
                 H=(0, 1, 2), I=(1, 3), J=(1, 4))


def rectangles(bitmap):
    """Combine runs with equal x extents across successive rows."""
    active = {}
    result = []
    for y, row in enumerate(bitmap):
        edges = np.flatnonzero(np.diff(row, prepend=False, append=False))
        spans = set(zip(edges[::2].tolist(), edges[1::2].tolist()))
        for span in active.keys() - spans:
            x0, x1 = span
            top = active.pop(span)
            result.append([x0, top, x1-x0, y-top])
        for span in spans - active.keys():
            active[span] = y
    for (x0, x1), top in active.items():
        result.append([x0, top, x1-x0, len(bitmap)-top])
    return sorted(result, key=lambda rect: (rect[1], rect[0], rect[2], rect[3]))


def build_geometry(analysis):
    by_id = {r['sample_id']: r for r in analysis.recipes}
    by_id.setdefault('REF-A', {'material_a':'A', 'material_b':''})
    recipe_ids = sorted(by_id)
    nominal = round(ART_MM / GRID_MM)
    cells = nominal // CELL_PIXELS
    assert nominal == cells * CELL_PIXELS
    indexes = {name: i for i, name in enumerate(recipe_ids)}
    lookup = np.asarray([indexes[r['sample_id']] for r in analysis.recipes])
    height, width = analysis.labels.shape
    scale = cells / max(width, height)
    h, w = max(1, round(height*scale)), max(1, round(width*scale))
    ys = ((np.arange(h)+.5)*height/h).astype(int)
    xs = ((np.arange(w)+.5)*width/w).astype(int)
    top, left = (cells-h)//2, (cells-w)//2
    recipes = np.full((cells,cells), indexes['REF-A'], dtype=np.uint8)
    sampled = analysis.labels[np.ix_(ys,xs)]
    recipes[top:top+h,left:left+w] = np.where(sampled >= 0, lookup[sampled], indexes['REF-A'])
    grid_recipes = recipes.repeat(CELL_PIXELS, axis=0).repeat(CELL_PIXELS, axis=1)
    centers = (np.arange(nominal)+.5) * GRID_MM
    masks = np.zeros((len(LAYERS), nominal, nominal), dtype=bool)
    for index, recipe_id in enumerate(recipe_ids):
        recipe = by_id[recipe_id]
        y, x = np.where(grid_recipes == index)
        a, b = recipe['material_a'], recipe['material_b']
        if not b:
            for layer in MATERIALS[a]:
                masks[layer, y, x] = True
            continue
        pitch = float(recipe['pitch_mm'])
        side = float(recipe['minority_square_side_mm'])
        clearance = float(recipe['silk_clearance_mm'])
        fraction = float(recipe['nominal_b_percent']) / 100
        radius = np.maximum(abs(centers[x] % pitch - pitch/2), abs(centers[y] % pitch - pitch/2))
        dot = radius < side/2
        if a+b == 'DE':
            gold = ~dot if fraction <= .5 else dot
            silk = radius < side/2-clearance if fraction <= .5 else radius >= side/2+clearance
            masks[0, y, x] = gold
            masks[1, y, x] = gold
            masks[2, y, x] = silk
        else:
            foreground, background = (b, a) if fraction <= .5 else (a, b)
            for layer in range(3):
                masks[layer, y, x] = np.where(
                    dot, layer in MATERIALS[foreground], layer in MATERIALS[background]
                )
    exposed_copper = masks[0] & masks[1]
    radius_px = round(.18 / GRID_MM)
    protected = maximum_filter(exposed_copper, size=2*radius_px+1)
    preserve = grid_recipes == recipe_ids.index('REF-H') if 'REF-H' in recipe_ids else False
    silk_removed = int(np.count_nonzero(masks[2] & protected & np.logical_not(preserve)))
    masks[2] &= ~protected | preserve
    outline = None
    if analysis.contour is not None:
        import cv2
        # Use the same fitted canvas as the recipe grid. EDA's Y axis points up.
        points = (analysis.contour + .5) * [w / width, h / height] + [left, top]
        points *= CELL_PIXELS * GRID_MM
        outline = np.round(points * [1, -1] + [MARGIN_MM, BOARD_MM-MARGIN_MM], 5).tolist()
        outline.append(outline[0])
        interior = np.zeros((nominal, nominal), dtype=np.uint8)
        pixels = np.rint(points / GRID_MM - .5).astype(np.int32)
        cv2.fillPoly(interior, [pixels], 1)
        # Prevent copper, mask openings, and silk from crossing the routed edge.
        safe = cv2.erode(interior, np.ones((21,21), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0)
        masks &= safe.astype(bool)
    geometry = {name: rectangles(mask) for name, mask in zip(LAYERS, masks) if mask.any()}
    for name, mask in zip(LAYERS, masks):
        assert sum(w*h for _, _, w, h in geometry.get(name, [])) == np.count_nonzero(mask)
    result = dict(
        boardMm=BOARD_MM, gridMm=GRID_MM, marginMm=MARGIN_MM,
        mask=analysis.report['palette']['key'], layers=geometry,
        summary=dict(sample_grid=[cells,cells], artwork_grid=[w,h],
                     removed_silk_pixels=silk_removed,
                     rectangles={name:len(rects) for name,rects in geometry.items()}),
    )
    if outline is not None:
        result['outlineMm'] = outline
        result['summary']['outline_vertices'] = len(outline)-1
        result['summary']['edge_margin_mm'] = .2
    return result
