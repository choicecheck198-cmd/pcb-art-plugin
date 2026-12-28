import argparse
import json
from pathlib import Path

from PIL import Image
from skimage.data import astronaut

from .geometry import build_geometry
from .pipeline import MASKS, analyze, save_analysis


def main():
    parser = argparse.ArgumentParser(description='Generate PCB artwork from one photo and one solder-mask color card.')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--image', type=Path)
    source.add_argument('--demo', action='store_true')
    parser.add_argument('--mask', choices=MASKS, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--segments', type=int, default=950)
    parser.add_argument('--compactness', type=float, default=9)
    parser.add_argument('--merge-delta-e', type=float, default=6)
    parser.add_argument('--geometry', action='store_true')
    parser.add_argument('--remove-background', action='store_true')
    args = parser.parse_args()
    opened = Image.fromarray(astronaut()) if args.demo else Image.open(args.image)
    with opened as image:
        result = analyze(image, args.mask, args.segments, args.compactness, args.merge_delta_e,
                         remove_background=args.remove_background)
    if args.geometry:
        geometry = build_geometry(result)
        (args.output).mkdir(parents=True, exist_ok=True)
        (args.output/'geometry.json').write_text(
            json.dumps(geometry, separators=(',',':')), encoding='utf-8',
        )
        result.report['geometry'] = geometry['summary']
    save_analysis(result, args.output)
    print(f'{result.report["merged_regions"]} regions, {result.report["palette"]["distinct_colors"]} colors.')


if __name__ == '__main__':
    main()
