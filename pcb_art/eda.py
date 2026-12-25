"""Submit one server-generated board to the existing EasyEDA CLI adapter."""

import json
from pathlib import Path
import shutil
import subprocess
from threading import Lock
from uuid import uuid4

from .pipeline import ROOT

WRITE_LOCK = Lock()


def write_board(geometry):
    pwsh = shutil.which('pwsh')
    if not pwsh or not shutil.which('lceda-pro'):
        return {'error': '请确认 PowerShell 7 和嘉立创 EDA CLI 已安装并加入 PATH。'}
    job = ROOT / 'runs' / uuid4().hex
    logs = job / 'cli'
    try:
        job.mkdir(parents=True)
        source = job / 'geometry.json'
        source.write_text(json.dumps(geometry, separators=(',', ':')), encoding='utf-8')
        with WRITE_LOCK, (job / 'console.log').open('wb') as console:
            result = subprocess.run([
                pwsh, '-NoProfile', '-NonInteractive', '-File', str(ROOT/'eda/new-board.ps1'),
                '-GeometryFile', str(source), '-RunFolder', str(logs),
            ], cwd=ROOT, stdout=console, stderr=subprocess.STDOUT)
        if result.returncode:
            return {'error': f'写板失败，请检查 EDA 桌面端及日志 {job}'}
        project = json.loads((logs/'create.json').read_text(encoding='utf-8-sig'))['value']
        drawing = json.loads((logs/'draw.json').read_text(encoding='utf-8-sig'))['value']
        if not drawing['persist']['ok'] or not drawing['preview'] or drawing['mask'] != geometry['mask']:
            return {'error': f'未能确认工程保存和预览状态，请检查 {job}'}
        return {'project': project['project']}
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {'error': f'无法确认写板结果，{error}。请检查 {job}'}
