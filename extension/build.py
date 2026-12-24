"""Build the extension using the EasyEDA SDK's entry format and archive structure."""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def main():
    root = Path(__file__).resolve().parent
    output = root.parent/'dist'
    output.mkdir(exist_ok=True)
    metadata = json.loads((root/'extension.json').read_text(encoding='utf-8'))
    target = output/f'{metadata["name"]}_v{metadata["version"]}.eext'
    with ZipFile(target, 'w', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        archive.write(root/'extension.json', 'extension.json')
        archive.write(root/'index.js', 'dist/index.js')
    print(target)


if __name__ == '__main__':
    main()
