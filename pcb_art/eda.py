"""Discover active PCB tabs and import only into the explicitly selected tab."""

import json
import shutil
import subprocess
from threading import Lock
from uuid import uuid4

from .pipeline import ROOT

EDA = ROOT / 'eda'
WRITE_LOCK = Lock()


def diagnostic(error):
    """Explain the failing step and give a recovery action without exposing raw CLI output."""
    message = str(error)
    lower = message.lower()
    if 'code exceeds' in lower:
        return '写入脚本超过 CLI 的 1 MiB 限制，尚未执行。', '重启新版工作台，刷新目标后重试。新版从本地文件读取图层。'
    if 'PATH' in message or 'lceda-pro' in lower:
        return '找不到嘉立创 EDA CLI。', '在 PowerShell 中运行 Get-Command lceda-pro，确认安装路径后重启工作台。'
    if '确认替换' in message:
        return message, '确认目标板可改外形后勾选「替换现有矩形板框」，或选择空白 PCB，再刷新目标重试。'
    if '板框' in message and '请检查' not in message:
        return message, '选择空白 PCB，或使用宽高均至少 100 mm 的单个矩形板框。刷新目标后再次导入。'
    if '切换' in message or '标签' in message or 'session' in lower:
        return message, '在嘉立创 EDA 中打开目标 PCB 编辑页，点击「刷新目标」，选中正确的工程和板名后重试。'
    if '图层文件' in message or 'readfile' in lower or 'permission' in lower or '权限' in message:
        return message, '检查 EDA 桌面端的本地文件访问权限及工程 runs 目录，再刷新目标重试。'
    if '图层数据不完整' in message:
        return message, '重新选择原图生成图层，再检查目标 PCB。'
    if 'timeout' in lower or '超时' in message or '无法确认' in message or '保存' in message:
        return message, '查看 EDA 是否仍在写入。若已出现图案，请先确认保存状态。确认未写入后再刷新目标重试。'
    if 'Image primitive failed' in message:
        return message, '检查当前板的图层是否可编辑，确认失败的图元已撤回，再刷新目标重试。'
    return message, '检查 EDA 桌面端是否处于半离线模式、目标 PCB 是否可编辑。核对板上图案后刷新目标重试。'


def cli(*args, timeout=15):
    executable = shutil.which('lceda-pro')
    if not executable:
        raise RuntimeError('找不到嘉立创 EDA CLI，请检查 lceda-pro 是否在 PATH 中。')
    try:
        process = subprocess.run([executable, *args], capture_output=True, timeout=timeout,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        response = json.loads(process.stdout.decode('utf-8-sig'))
    except subprocess.TimeoutExpired as error:
        raise RuntimeError('EDA CLI 响应超时，写入结果尚未确认。') from error
    except (OSError, ValueError) as error:
        raise RuntimeError('无法确认 EDA 返回结果，请检查桌面端和当前 PCB。') from error
    if process.returncode or not response.get('ok'):
        detail = response.get('error', {})
        if isinstance(detail, dict):
            raise RuntimeError(detail.get('message', 'EDA CLI 调用失败。'))
        raise RuntimeError(str(detail))
    return response['value']


def targets():
    boards = []
    for session in cli('session', 'list'):
        if session['status'] != 'alive' or session.get('headless'):
            continue
        sid = session['sessionId']
        current = cli('invoke', '--session', sid, '--code-file', str(EDA/'current.js'))
        if current:
            boards.append(dict(current, session=sid))
    return boards


def write_board(geometry, target, replace_outline=False):
    with WRITE_LOCK:
        current = next((item for item in targets() if item == target), None)
        if not current:
            raise RuntimeError('当前 PCB 已切换，请重新读取目标板。')
        job = ROOT / 'runs' / uuid4().hex
        job.mkdir(parents=True)
        (job/'geometry.json').write_text(json.dumps(geometry), encoding='utf-8')
        script = job/'import.js'
        body = (EDA/'draw.js').read_text(encoding='utf8')
        script.write_text(
            f'const identity={json.dumps(dict(current, replaceOutline=replace_outline))};\n'
            f'const geometryPath={json.dumps((job/"geometry.json").as_posix())};\n'
            + (EDA/'load-geometry.js').read_text(encoding='utf8') + '\n' + body, encoding='utf8')
        drawing = cli('invoke', '--session', current['session'], '--code-file', str(script),
                      '--timeout', '240000', timeout=255)
        (job/'draw.json').write_text(json.dumps(drawing), encoding='utf-8')
        if drawing['tab'] != current['tab'] or not drawing['persist']['ok']:
            raise RuntimeError('请在 EDA 中核对当前 PCB 的保存状态。')
        return {'project': current['project'], 'pcb': current['name']}
