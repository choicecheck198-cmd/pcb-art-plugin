"""SLIC superpixels and adjacent-region merging in CIELAB."""

import heapq

import numpy as np
from scipy.ndimage import binary_dilation, find_objects
from skimage import color

from .styleanime import PART_NAMES


def split_by_part(labels, parts):
    """Split a superpixel wherever the semantic part changes, preserving masked pixels."""
    visible = labels >= 0
    result = np.full_like(labels, -1)
    keys = labels[visible] * len(PART_NAMES) + parts[visible]
    unique, inverse = np.unique(keys, return_inverse=True)
    result[visible] = inverse
    return result, unique % len(PART_NAMES)

def region_statistics(labels, lab):
    visible = labels >= 0
    ids = labels[visible]
    counts = np.bincount(ids)
    totals = np.column_stack([
        np.bincount(ids, weights=channel[visible])
        for channel in np.moveaxis(lab, -1, 0)
    ])
    return counts, totals


def merge_regions(labels, lab, threshold, parts=None):
    counts, totals = region_statistics(labels, lab)
    means = totals / counts[:, None]
    parent = np.arange(len(counts))
    revision = np.zeros(len(counts), dtype=int)
    neighbors = [set() for _ in counts]
    edges = np.concatenate([
        np.stack((labels[:, :-1], labels[:, 1:]), axis=-1).reshape(-1, 2),
        np.stack((labels[:-1, :], labels[1:, :]), axis=-1).reshape(-1, 2),
    ])
    edges = edges[(edges[:, 0] != edges[:, 1]) & (edges >= 0).all(axis=1)]
    if parts is not None:
        edges = edges[parts[edges[:, 0]] == parts[edges[:, 1]]]
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    heap = []

    def queue_edges(node, adjacent):
        if not adjacent:
            return
        other = np.asarray(sorted(adjacent))
        distances = color.deltaE_ciede2000(means[node:node+1], means[other])
        for neighbor, distance in zip(other, distances):
            if distance <= threshold:
                a, b = sorted((node, int(neighbor)))
                heapq.heappush(heap, (float(distance), a, b, revision[a], revision[b]))

    for a, b in edges:
        neighbors[a].add(int(b))
        neighbors[b].add(int(a))
    for a, neighbors_of_a in enumerate(neighbors):
        queue_edges(a, {b for b in neighbors_of_a if b > a})

    while heap:
        _, a, b, va, vb = heapq.heappop(heap)
        if va != revision[a] or vb != revision[b]:
            continue
        if counts[a] < counts[b]:
            a, b = b, a
        parent[b] = a
        revision[a] += 1
        revision[b] += 1
        counts[a] += counts[b]
        totals[a] += totals[b]
        means[a] = totals[a] / counts[a]
        adjacent = (neighbors[a] | neighbors[b]) - {a, b}
        for node in adjacent:
            neighbors[node].discard(b)
            neighbors[node].add(a)
        neighbors[a] = adjacent
        neighbors[b].clear()
        queue_edges(a, adjacent)

    for node in range(len(parent)):
        while parent[node] != parent[parent[node]]:
            parent[node] = parent[parent[node]]
    visible = labels >= 0
    result = np.full_like(labels, -1)
    roots, compact = np.unique(parent[labels[visible]], return_inverse=True)
    result[visible] = compact
    return result, None if parts is None else parts[roots]


def eye_skin_islands(labels, region_parts, lab, counts):
    """Find low-contrast skin islands enclosed by one larger skin region above an eye."""
    skin = PART_NAMES.index('skin')
    eye_bounds = []
    for eye in ('l_eye', 'r_eye'):
        regions = np.flatnonzero(region_parts == PART_NAMES.index(eye))
        ys, xs = np.where(np.isin(labels, regions))
        if xs.size:
            eye_bounds.append((xs.min(), xs.max() + 1, ys.min()))
    if not eye_bounds:
        return {}

    boxes = find_objects(labels + 1, max_label=len(counts))
    replacements = {}
    for region in np.flatnonzero((region_parts == skin) & (counts <= .004 * counts.sum())):
        ys, xs = boxes[region]
        if not any(left <= xs.start and xs.stop <= right and
                   0 <= top - ys.stop <= .6 * (right - left) for left, right, top in eye_bounds):
            continue
        if (ys.start == 0 or xs.start == 0 or ys.stop == labels.shape[0] or
                xs.stop == labels.shape[1]):
            continue
        window = (slice(ys.start - 1, ys.stop + 1), slice(xs.start - 1, xs.stop + 1))
        local_labels = labels[window]
        inside = local_labels == region
        edge = binary_dilation(inside, structure=np.ones((3, 3), dtype=bool)) & ~inside
        neighbors = np.unique(local_labels[edge])
        if len(neighbors) != 1:
            continue
        parent = neighbors[0]
        if parent < 0 or region_parts[parent] != skin or counts[region] > .02 * counts[parent]:
            continue
        inside_color = lab[window][inside].mean(axis=0)
        edge_color = lab[window][edge].mean(axis=0)
        if abs(inside_color[0] - edge_color[0]) <= 2 and color.deltaE_ciede2000(inside_color, edge_color) <= 2.5:
            replacements[region] = parent
    return replacements


def to_uint8(rgb):
    return np.rint(np.clip(rgb, 0, 1) * 255).astype(np.uint8)
